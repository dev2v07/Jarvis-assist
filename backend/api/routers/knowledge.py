"""Knowledge, mentor, music/DAW and coding API router."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel


class MentorProgressRequest(BaseModel):
    completed: bool = False
    score: int = 0
    note: str = ""

class MentorExerciseRequest(BaseModel):
    code: str
    timeout: int = 8

class SandboxRunRequest(BaseModel):
    project: str
    code: str
    timeout: int = 8

class CodingProjectRequest(BaseModel):
    project: str
    files: dict[str, str]
    run_tests: bool = True

class DawActionRequest(BaseModel):
    action: str
    daw: str = ""
    project_path: str = ""
    confirmed: bool = False

class DawSnapshotRequest(BaseModel):
    project_path: str
    snapshot_name: str = "checkpoint"
    confirmed: bool = False


def create_knowledge_router(
    *,
    knowledge_index_service,
    knowledge_search_service,
    music_intelligence_service,
    music_production_service,
    guitar_encyclopedia_service,
    psychology_service,
    literature_service,
    daw_control_service,
    mixing_service,
    programming_mentor_service,
    coding_sandbox_service,
    voice_production_service,
):
    router = APIRouter()

    @router.get("/knowledge/index")
    def knowledge_index_status():
        """Report the read-only Knowledge 3.0 foundation index."""
        return knowledge_index_service.summary()


    @router.get("/knowledge/integrity")
    def knowledge_integrity():
        return knowledge_index_service.integrity()


    @router.get("/knowledge/search")
    def knowledge_search(query: str, limit: int = 20):
        """Search verified local knowledge, programming lessons and local music metadata."""
        return {"query": query, "results": knowledge_search_service.search(query, limit)}


    @router.get("/knowledge/answer")
    def knowledge_answer(query: str):
        """Resolve a local answer and expose a linked WAV when one is ready."""
        return {"query": query, "answer": knowledge_search_service.answer(query)}


    @router.get("/knowledge/catalog")
    def knowledge_catalog(offset: int = 0, limit: int = 50, kind: str = "", status: str = ""):
        catalog = knowledge_search_service.catalog()
        rows = catalog["records"]
        if kind:
            rows = [row for row in rows if row["kind"] == kind]
        if status:
            rows = [row for row in rows if row["content_status"] == status]
        start = max(0, int(offset))
        count = max(1, min(int(limit), 100))
        return {"total": len(rows), "offset": start, "limit": count,
                "collisions": catalog["collisions"], "records": rows[start:start + count]}


    @router.get("/knowledge/items/{canonical_id}")
    def knowledge_item(canonical_id: str):
        item = knowledge_search_service.get(canonical_id)
        if item is None:
            raise HTTPException(status_code=404, detail="knowledge item not found")
        return item


    @router.get("/knowledge/context")
    def knowledge_context(query: str, limit: int = 6):
        return knowledge_search_service.context_bundle(query, limit)


    @router.get("/knowledge/music/summary")
    def music_knowledge_summary():
        return music_intelligence_service.summary()


    @router.get("/knowledge/music/search")
    def music_knowledge_search(query: str, limit: int = 30):
        return {"query": query, "results": music_intelligence_service.search(query, limit)}


    @router.get("/knowledge/music/artist")
    def music_artist_report(name: str):
        try:
            return music_intelligence_service.artist_report(name)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc


    @router.post("/knowledge/music/compare")
    def music_compare_artists(names: list[str]):
        return music_intelligence_service.compare_artists(names)


    @router.get("/knowledge/music/recommend")
    def music_recommend(name: str, limit: int = 10):
        try:
            return music_intelligence_service.recommend_similar(name, limit)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc


    @router.get("/knowledge/music/metadata")
    def music_metadata_analysis():
        return music_intelligence_service.metadata_analysis()


    @router.get("/knowledge/audio/summary")
    def audio_knowledge_summary():
        return music_production_service.summary()


    @router.get("/knowledge/audio/search")
    def audio_knowledge_search(query: str, limit: int = 30):
        return {"query": query, "results": music_production_service.search(query, limit)}


    @router.get("/knowledge/daw/summary")
    def daw_summary():
        return daw_control_service.summary()


    @router.get("/knowledge/daw/search")
    def daw_search(query: str = ""):
        return {"query": query, "results": daw_control_service.search(query)}


    @router.get("/knowledge/daw/plugins")
    def daw_plugins(query: str = "", limit: int = 250):
        return daw_control_service.plugin_inventory(query, limit)


    @router.get("/knowledge/daw/project")
    def daw_project_inspect(project_path: str):
        try:
            return daw_control_service.inspect_project(project_path)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=f"Папка не найдена: {exc}") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


    @router.get("/knowledge/daw/project/report")
    def daw_project_report(project_path: str):
        try:
            return daw_control_service.project_report(project_path)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=f"Папка не найдена: {exc}") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


    @router.post("/knowledge/daw/project/snapshot")
    def daw_project_snapshot(request: DawSnapshotRequest):
        try:
            return daw_control_service.snapshot_project(request.project_path, request.snapshot_name, request.confirmed)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=f"Папка не найдена: {exc}") from exc
        except FileExistsError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc


    @router.post("/knowledge/daw/action/plan")
    def daw_action_plan(request: DawActionRequest):
        try:
            return daw_control_service.plan_action(request.action, request.daw, request.project_path)
        except (FileNotFoundError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


    @router.post("/knowledge/daw/action/execute")
    def daw_action_execute(request: DawActionRequest):
        try:
            return daw_control_service.execute_action(
                request.action, request.daw, request.project_path, request.confirmed
            )
        except (FileNotFoundError, ValueError, OSError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


    @router.post("/knowledge/mixing/analyze")
    def mixing_analyze(audio_path: str):
        try:
            return mixing_service.analyze(audio_path)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=f"Файл не найден: {exc}") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


    @router.post("/knowledge/mixing/suggest")
    def mixing_suggest(audio_path: str, instrument: str = ""):
        try:
            return mixing_service.suggest_chain(audio_path, instrument)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=f"Файл не найден: {exc}") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


    @router.post("/knowledge/mixing/render-preview")
    def mixing_render_preview(audio_path: str, preset: str = "clean_headroom", confirmed: bool = False):
        try:
            return mixing_service.render_preview(audio_path, preset, confirmed)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=f"Файл не найден: {exc}") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


    @router.post("/knowledge/mixing/compare")
    def mixing_compare(mix_path: str, reference_path: str):
        try:
            return mixing_service.compare(mix_path, reference_path)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=f"Файл не найден: {exc}") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


    @router.post("/knowledge/mastering/report")
    def mastering_report(audio_path: str):
        try:
            return mixing_service.mastering_report(audio_path)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=f"Файл не найден: {exc}") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


    @router.post("/knowledge/mastering/suggest")
    def mastering_suggest(audio_path: str, genre: str = "", goal: str = ""):
        try:
            return mixing_service.suggest_mastering_chain(audio_path, genre, goal)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=f"Файл не найден: {exc}") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


    @router.get("/mentor/voice/lessons")
    def voice_lessons(category: str = ""):
        return {"lessons": voice_production_service.lessons(category)}


    @router.get("/mentor/voice/search")
    def voice_lesson_search(query: str, limit: int = 20):
        return {"query": query, "results": voice_production_service.search(query, limit)}


    @router.get("/mentor/voice/workflow")
    def voice_workflow(guitars: str = "", scope: str = "", issue: str = "", session_id: str = "", command: str = ""):
        """Build a safe, step-by-step vocal troubleshooting session."""
        return voice_production_service.workflow(guitars=guitars, scope=scope, issue=issue, session_id=session_id, command=command)


    @router.get("/knowledge/guitars/summary")
    def guitar_summary():
        return guitar_encyclopedia_service.summary()


    @router.get("/knowledge/guitars/search")
    def guitar_search(query: str, limit: int = 20):
        return {"query": query, "results": guitar_encyclopedia_service.search(query, limit)}


    @router.post("/knowledge/guitars/compare")
    def guitar_compare(ids: list[str]):
        return {"models": guitar_encyclopedia_service.compare(ids)}


    @router.get("/mentor/psychology/safety")
    def psychology_safety():
        return psychology_service.safety()


    @router.get("/mentor/psychology/cards")
    def psychology_cards(topic: str = ""):
        return {"cards": psychology_service.cards(topic)}


    @router.get("/mentor/psychology/search")
    def psychology_search(query: str, limit: int = 20):
        return {"query": query, "results": psychology_service.search(query, limit)}


    @router.get("/knowledge/literature/works")
    def literature_works(author: str = ""):
        return {"works": literature_service.works(author)}


    @router.get("/knowledge/literature/search")
    def literature_search(query: str, limit: int = 20):
        return {"query": query, "results": literature_service.search(query, limit)}


    @router.get("/mentor/programming/lessons")
    def programming_lessons(language: str = ""):
        return {"lessons": programming_mentor_service.lessons(language), "progress": programming_mentor_service.progress()}


    @router.get("/mentor/programming/progress")
    def programming_progress_summary():
        return programming_mentor_service.progress()


    @router.get("/mentor/programming/lessons/{lesson_id}")
    def programming_lesson(lesson_id: str):
        lesson = programming_mentor_service.get(lesson_id)
        if not lesson:
            raise HTTPException(status_code=404, detail="Programming lesson not found")
        return {"lesson": lesson, "progress": programming_mentor_service.progress().get("lessons", {}).get(lesson_id)}


    @router.post("/mentor/programming/lessons/{lesson_id}/progress")
    def programming_progress(lesson_id: str, payload: MentorProgressRequest):
        try:
            return programming_mentor_service.save_progress(lesson_id, payload.completed, payload.score, payload.note)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Programming lesson not found") from exc


    @router.post("/mentor/programming/lessons/{lesson_id}/check")
    def programming_exercise_check(lesson_id: str, payload: MentorExerciseRequest):
        try:
            lesson = programming_mentor_service.get(lesson_id)
            if not lesson:
                raise HTTPException(status_code=404, detail="Programming lesson not found")
            language = str(lesson.get("language", "")).lower()
            result = coding_sandbox_service.run_python(f"mentor-{lesson_id}", payload.code, payload.timeout) if language == "python" else {"ok": True, "returncode": 0, "stdout": "", "stderr": "", "execution": "static_only"}
            evaluation = programming_mentor_service.evaluate(
                lesson_id, payload.code, result.get("stdout", ""), result.get("stderr", "")
            )
            evaluation["sandbox"] = {key: result.get(key) for key in ("ok", "timed_out", "returncode")}
            if evaluation["passed"]:
                programming_mentor_service.save_progress(lesson_id, True, evaluation["score"], "Автоматическая проверка упражнения пройдена")
            return evaluation
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Programming lesson not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


    @router.post("/coding/sandbox/python")
    def coding_sandbox_python(payload: SandboxRunRequest):
        try:
            return coding_sandbox_service.run_python(payload.project, payload.code, payload.timeout)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


    @router.post("/coding/sandbox/javascript")
    def coding_sandbox_javascript(payload: SandboxRunRequest):
        try:
            return coding_sandbox_service.run_javascript(payload.project, payload.code, payload.timeout)
        except (RuntimeError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


    @router.post("/coding/projects/python")
    def coding_create_python_project(payload: CodingProjectRequest):
        try:
            return coding_sandbox_service.create_python_project(payload.project, payload.files, payload.run_tests)
        except FileExistsError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


    @router.post("/coding/projects/javascript")
    def coding_create_javascript_project(payload: CodingProjectRequest):
        try:
            return coding_sandbox_service.create_javascript_project(payload.project, payload.files, payload.run_tests)
        except FileExistsError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except (RuntimeError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


    # -----------------------------

    return router
