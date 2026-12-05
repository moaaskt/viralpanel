import logging
import time
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from viralpanel.celery_app import celery_app
from viralpanel.config import get_settings
from viralpanel.database import SessionLocal
from viralpanel.discovery.service import DiscoveryService
from viralpanel.discovery.tiktok import MockDiscoveryScraper, TikTokDiscoveryScraper
from viralpanel.idempotency import IdempotencyManager
from viralpanel.media.downloader import MediaDownloader, MockMediaDownloader
from viralpanel.media.transcriber import MockTranscriber, WhisperTranscriber
from viralpanel.models import PipelineRun, Script, SourceVideo
from viralpanel.publishing.base import MockPublisher
from viralpanel.publishing.service import PublishingService
from viralpanel.media.visual_gate import SourceVisualQualityError
from viralpanel.scripting.gemini import FallbackScriptWriter, MockGeminiScriptWriter
from viralpanel.scripting.service import InsufficientSpeechError, ScriptingService

logger = logging.getLogger(__name__)
from viralpanel.studio.avatar import AudioReactiveAvatarAnimator, MockAvatarAnimator
from viralpanel.studio.service import StudioService
from viralpanel.studio.voice import FallbackVoiceSynthesizer, MockVoiceSynthesizer
from viralpanel.telegram.client import MockTelegramClient, TelegramClient
from viralpanel.telegram.service import SupervisionService


def build_default_services(
    mock: bool | None = None,
    stop_after: str | None = None,
) -> tuple[
    DiscoveryService,
    ScriptingService,
    StudioService,
    SupervisionService | None,
    PublishingService | None,
]:
    if stop_after is not None and stop_after != "production":
        raise ValueError(f"Unsupported stop_after stage: {stop_after}")

    settings = get_settings()
    effective_mock = settings.pipeline_mock_mode if mock is None else mock

    if effective_mock:
        discovery = DiscoveryService(scraper=MockDiscoveryScraper())
        scripting = ScriptingService(MockMediaDownloader(), MockTranscriber(), MockGeminiScriptWriter())
        studio = StudioService(
            voice_synthesizer=MockVoiceSynthesizer(),
            avatar_animator=MockAvatarAnimator(),
        )
        if stop_after == "production":
            return (discovery, scripting, studio, None, None)

        supervision = SupervisionService(
            client=MockTelegramClient(),
            supervised_mode=settings.telegram_supervised_mode,
        )
        publishing = PublishingService(
            publishers={
                "tiktok": MockPublisher("tiktok"),
                "instagram": MockPublisher("instagram"),
                "youtube": MockPublisher("youtube"),
            },
            notifier=supervision.notifier,
        )
        return (
            discovery,
            scripting,
            studio,
            supervision,
            publishing,
        )

    discovery = DiscoveryService(scraper=TikTokDiscoveryScraper(use_fallback=False))
    scripting = ScriptingService(
        MediaDownloader(),
        WhisperTranscriber(model_size=settings.whisper_model),
        FallbackScriptWriter(),
    )
    studio = StudioService(
        voice_synthesizer=FallbackVoiceSynthesizer(),
        avatar_animator=AudioReactiveAvatarAnimator(),
    )
    if stop_after == "production":
        return (discovery, scripting, studio, None, None)

    if not settings.telegram_bot_token:
        raise ValueError("TELEGRAM_BOT_TOKEN is required when PIPELINE_MOCK_MODE=false")

    tg_client = TelegramClient(
        bot_token=settings.telegram_bot_token,
        default_chat_id=settings.telegram_chat_id,
    )
    supervision = SupervisionService(
        client=tg_client,
        supervised_mode=settings.telegram_supervised_mode,
    )
    publishing = PublishingService(notifier=supervision.notifier)
    return (
        discovery,
        scripting,
        studio,
        supervision,
        publishing,
    )


def _run_pipeline(
    run: PipelineRun,
    db: Session,
    discovery_service: DiscoveryService,
    scripting_service: ScriptingService | None,
    studio_service: StudioService | None,
    supervision_service: SupervisionService | None,
    publishing_service: PublishingService | None,
    stop_after: str | None = None,
) -> dict:
    if stop_after is not None and stop_after != "production":
        raise ValueError(f"Unsupported stop_after stage: {stop_after}")

    summary: dict = dict(run.run_metadata or {})
    if stop_after is not None:
        summary["stop_after"] = stop_after

    if supervision_service:
        supervision_service.notifier.notify_pipeline_started(run.id, summary.get("run_date", ""))

    resumed_candidate = db.scalar(
        select(SourceVideo)
        .where(
            SourceVideo.claimed_run_id == run.id,
            SourceVideo.status.in_(("analyzing", "scripted")),
        )
        .order_by(SourceVideo.score.desc())
        .limit(1)
    )

    if resumed_candidate is not None:
        best = discovery_service.renew_lease_fenced(
            db=db,
            source_id=resumed_candidate.id,
            expected_token=resumed_candidate.reservation_token,
            run_id=run.id,
        )
        candidates = [best]
        summary.update(
            selected_video_id=best.id,
            selected_video_url=best.url,
            selected_video_score=best.score,
            resumed_from_status=best.status,
        )
    else:
        run.stage = "discovery"
        db.commit()
        candidates, best = discovery_service.run_discovery_cycle(db=db, run_id=run.id)
        summary.update(
            collected_count=len(candidates),
            selected_video_id=best.id if best else None,
            selected_video_url=best.url if best else None,
            selected_video_score=best.score if best else None,
        )
        if supervision_service:
            supervision_service.notifier.notify_stage_completed(
                run.id,
                "discovery",
                {"collected": len(candidates), "selected_score": best.score if best else None},
            )

    if best is None or scripting_service is None:
        return summary

    script = None
    if resumed_candidate is not None and best.status == "scripted":
        script = db.scalar(
            select(Script)
            .where(Script.source_video_id == best.id)
            .order_by(Script.version.desc())
            .limit(1)
        )

    if script is None:
        run.stage = "scripting"
        db.commit()

        selected_candidate = best
        skipped_urls: list[str] = []
        max_candidate_attempts = 15

        for attempt in range(1, max_candidate_attempts + 1):
            if selected_candidate is None:
                break
            try:
                script = scripting_service.process(db=db, run_id=run.id, source=selected_candidate)
                best = selected_candidate
                summary.update(
                    selected_video_id=best.id,
                    selected_video_url=best.url,
                    selected_video_score=best.score,
                    candidate_attempts=attempt,
                )
                break
            except SourceVisualQualityError as exc:
                logger.warning("Tentativa %d/%d rejeitada (triagem visual: %s)", attempt, max_candidate_attempts, exc)
                skipped_urls.append(selected_candidate.url)
                selected_candidate = discovery_service.select_best_candidate(db=db, run_id=run.id)
            except InsufficientSpeechError as exc:
                logger.warning("Tentativa %d/%d rejeitada (sem fala suficiente): %s", attempt, max_candidate_attempts, exc)
                skipped_urls.append(selected_candidate.url)
                selected_candidate = discovery_service.select_best_candidate(db=db, run_id=run.id)
            except Exception as exc:
                logger.warning(
                    "Tentativa %d/%d falhou no vídeo %s: %s. Tentando próximo candidato...",
                    attempt,
                    max_candidate_attempts,
                    selected_candidate.url,
                    exc,
                )
                skipped_urls.append(selected_candidate.url)
                selected_candidate = discovery_service.select_best_candidate(db=db, run_id=run.id)

        if skipped_urls:
            summary["skipped_candidates"] = skipped_urls

        if script is None:
            raise RuntimeError(
                f"Nenhum candidato válido pôde ser roteirizado após {len(skipped_urls)} tentativas (rejeitados: {skipped_urls})"
            )

        summary.update(script_id=script.id, script_hook=script.hook)
        if supervision_service:
            supervision_service.notifier.notify_stage_completed(
                run.id, "scripting", {"script_id": script.id, "hook": script.hook}
            )
    else:
        summary.update(script_id=script.id, script_hook=script.hook)

    if studio_service is None:
        return summary

    run.stage = "production"
    db.commit()
    final_asset = studio_service.produce(db=db, run_id=run.id, script=script)
    summary.update(
        final_asset_id=final_asset.id,
        final_video_path=final_asset.file_path,
        final_video_duration=final_asset.duration_seconds,
    )
    if supervision_service:
        supervision_service.notifier.notify_stage_completed(
            run.id,
            "production",
            {"final_asset_id": final_asset.id, "duration": final_asset.duration_seconds},
        )

    if stop_after == "production" or supervision_service is None:
        return summary

    run.stage = "supervision"
    run.run_metadata = summary
    db.commit()
    approval_status = supervision_service.handle_post_production(
        db=db,
        run=run,
        final_asset=final_asset,
        hook=script.hook or "",
        score=best.score,
    )
    summary["approval_status"] = approval_status

    # Se aprovado (modo automático ou pré-aprovado), avança diretamente para a publicação oficial
    if approval_status == "approved" and publishing_service:
        run.stage = "publishing"
        db.commit()
        publications = publishing_service.publish_asset(
            db=db,
            asset=final_asset,
            script=script,
        )
        summary["published_count"] = len(publications)
        summary["published_urls"] = [p.url for p in publications if p.url]
        supervision_service.notifier.notify_stage_completed(
            run.id,
            "publishing",
            {"published_count": len(publications), "platforms": [p.platform for p in publications]},
        )

    supervision_service.notifier.notify_pipeline_success(run.id, summary)
    return summary


@celery_app.task(
    name="viralpanel.tasks.trigger_daily_pipeline",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=600,
    max_retries=5,
)
def trigger_daily_pipeline(
    self,
    run_date: str | None = None,
    session_factory=None,
    locker=None,
    discovery_service: DiscoveryService | None = None,
    scripting_service: ScriptingService | None = None,
    studio_service: StudioService | None = None,
    supervision_service: SupervisionService | None = None,
    publishing_service: PublishingService | None = None,
    stop_after: str | None = None,
    existing_run_id: str | None = None,
):
    if stop_after is not None and stop_after != "production":
        raise ValueError(f"Unsupported stop_after stage: {stop_after}")

    run_date = run_date or date.today().isoformat()
    locker = locker or IdempotencyManager()
    key = f"daily:{run_date}"
    if not locker.acquire_lock(key, ttl_seconds=6 * 3600):
        return {"status": "skipped", "reason": "duplicate", "run_date": run_date}

    if discovery_service is None:
        (
            discovery_service,
            default_scripting,
            default_studio,
            default_supervision,
            default_publishing,
        ) = build_default_services(stop_after=stop_after)
        scripting_service = scripting_service or default_scripting
        studio_service = studio_service or default_studio
        supervision_service = supervision_service or default_supervision
        publishing_service = publishing_service or default_publishing

    if stop_after == "production":
        supervision_service = None
        publishing_service = None

    factory = session_factory or SessionLocal
    start = time.monotonic()
    with factory() as db:
        req_id = getattr(getattr(self, "request", None), "id", None)
        retries = getattr(getattr(self, "request", None), "retries", 0) or 0
        run: PipelineRun | None = None
        if existing_run_id:
            run = db.get(PipelineRun, existing_run_id)
        elif retries > 0 and req_id:
            failed_runs = db.scalars(
                select(PipelineRun)
                .where(PipelineRun.status == "failed")
                .order_by(PipelineRun.started_at.desc())
            ).all()
            for candidate_run in failed_runs:
                if (candidate_run.run_metadata or {}).get("celery_task_id") == req_id:
                    run = candidate_run
                    break

        if run is not None:
            run.status = "running"
            run.error_message = None
            db.commit()
        else:
            init_meta = {"run_date": run_date}
            if stop_after is not None:
                init_meta["stop_after"] = stop_after
            if req_id:
                init_meta["celery_task_id"] = req_id
            run = PipelineRun(stage="init", status="running", run_metadata=init_meta)
            db.add(run)
            db.commit()

        try:
            run.run_metadata = _run_pipeline(
                run,
                db,
                discovery_service,
                scripting_service,
                studio_service,
                supervision_service,
                publishing_service,
                stop_after=stop_after,
            )
            run.status = "completed"
        except Exception as exc:
            db.rollback()
            run.status = "failed"
            run.error_message = str(exc)
            if supervision_service:
                supervision_service.notifier.notify_error(run.id, run.stage, str(exc))
            locker.release_lock(key)
            raise
        finally:
            run.duration_seconds = time.monotonic() - start
            db.commit()
        meta = run.run_metadata or {}
        return {
            "status": run.status,
            "run_id": run.id,
            "run_date": run_date,
            "selected_video_id": meta.get("selected_video_id"),
            "script_id": meta.get("script_id"),
            "final_asset_id": meta.get("final_asset_id"),
            "approval_status": meta.get("approval_status"),
            "published_count": meta.get("published_count", 0),
        }
