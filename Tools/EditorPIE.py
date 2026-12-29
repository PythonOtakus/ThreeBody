# -*- coding: utf-8 -*-
"""Run INSIDE the already-open ThreeBody editor to start embedded PIE and capture a screenshot.

Invoke from the editor console:
    py E:/Projects/ThreeBody/Tools/EditorPIE.py

The script never ends PIE, never closes the editor, and never launches a standalone game.
"""
import os
import time
import traceback
import unreal

ROOT = r"E:/Projects/ThreeBody"
LOG_PATH = ROOT + "/Saved/Logs/EditorPIE.log"
SHOT_PATH = ROOT + "/Saved/Editor/editor-pie.png"

_state = {
    "phase": 0,
    "frames": 0,
    "t0": time.time(),
    "pie_t0": 0.0,
    "shot_t0": 0.0,
    "handle": None,
    "shot_task": None,
    "done": False,
}


def log(msg):
    line = "[EditorPIE] " + str(msg)
    try:
        unreal.log(line)
    except Exception:
        pass
    try:
        os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8") as fh:
            fh.write(time.strftime("%Y-%m-%d %H:%M:%S ") + line + "\n")
    except Exception:
        pass


def get_level_subsystem():
    return unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)


def stop_tick():
    if _state["handle"] is not None:
        try:
            unreal.unregister_slate_post_tick_callback(_state["handle"])
        except Exception as exc:
            log("unregister callback note: %s" % exc)
        _state["handle"] = None
    _state["done"] = True


def request_screenshot():
    os.makedirs(os.path.dirname(SHOT_PATH), exist_ok=True)
    try:
        if os.path.exists(SHOT_PATH):
            os.remove(SHOT_PATH)
    except Exception:
        pass
    try:
        _state["shot_task"] = unreal.AutomationLibrary.take_high_res_screenshot(1280, 720, SHOT_PATH)
        log("AutomationLibrary.take_high_res_screenshot requested: %s" % _state["shot_task"])
        return True
    except Exception:
        log("take_high_res_screenshot failed: " + traceback.format_exc())
    try:
        unreal.SystemLibrary.execute_console_command(None, "HighResShot 1280x720")
        log("Fallback console HighResShot requested")
    except Exception:
        log("HighResShot fallback failed: " + traceback.format_exc())
    return False


def tick(dt):
    _state["frames"] += 1
    try:
        les = get_level_subsystem()
        phase = _state["phase"]

        if phase == 0:
            if _state["frames"] < 5:
                return
            in_pie = False
            try:
                in_pie = bool(les.is_in_play_in_editor())
            except Exception:
                pass
            if in_pie:
                log("PIE already active; using current embedded session")
                _state["pie_t0"] = time.time()
                _state["phase"] = 1
                return
            settings = None
            try:
                settings = unreal.get_default_object(unreal.LevelEditorPlaySettings)
                if settings is not None:
                    try:
                        before = settings.get_editor_property("last_executed_play_mode_type")
                    except Exception as exc:
                        before = "unreadable:%s" % exc
                    log("PlaySettings mode before=%s (0=Selected Viewport embedded)" % before)
                    try:
                        settings.set_editor_property("last_executed_play_mode_type", 0)
                        log("PlaySettings mode forced to 0 (Selected Viewport embedded)")
                    except Exception as exc:
                        log("could not set play mode property in memory: %s" % exc)
            except Exception:
                log("get_default_object(LevelEditorPlaySettings) failed: " + traceback.format_exc())
            requested = False
            if settings is not None:
                try:
                    les.editor_request_begin_play_with_settings(settings)
                    requested = True
                    log("editor_request_begin_play_with_settings requested")
                except Exception:
                    log("begin_play_with_settings failed: " + traceback.format_exc())
            if not requested:
                les.editor_request_begin_play()
                log("editor_request_begin_play requested")
            _state["pie_t0"] = time.time()
            _state["phase"] = 1
            return

        if phase == 1:
            in_pie = False
            try:
                in_pie = bool(les.is_in_play_in_editor())
            except Exception as exc:
                log("is_in_play_in_editor error: %s" % exc)
            elapsed = time.time() - _state["pie_t0"]
            if in_pie and elapsed >= 18.0:
                log("PIE active for %.1fs; requesting high-res screenshot" % elapsed)
                request_screenshot()
                _state["shot_t0"] = time.time()
                _state["phase"] = 2
            elif elapsed >= 120.0:
                log("Timed out waiting for embedded PIE (in_pie=%s elapsed=%.1f)" % (in_pie, elapsed))
                stop_tick()
            return

        if phase == 2:
            exists = os.path.exists(SHOT_PATH)
            size = os.path.getsize(SHOT_PATH) if exists else 0
            waited = time.time() - _state["shot_t0"]
            if exists and size > 8192:
                log("Screenshot ready: %s (%d bytes) after %.1fs" % (SHOT_PATH, size, waited))
                stop_tick()
                return
            if waited >= 25.0:
                log("Screenshot file not observed after %.1fs (exists=%s size=%d)" % (waited, exists, size))
                try:
                    unreal.SystemLibrary.execute_console_command(None, "HighResShot 1280x720")
                    log("Requested fallback console HighResShot")
                except Exception as exc:
                    log("fallback HighResShot error: %s" % exc)
                stop_tick()
            return

    except Exception:
        log("TICK ERROR: " + traceback.format_exc())
        stop_tick()


def main():
    try:
        if os.path.exists(LOG_PATH):
            os.remove(LOG_PATH)
    except Exception:
        pass
    log("script start; engine=%s" % unreal.SystemLibrary.get_engine_version())
    try:
        _state["handle"] = unreal.register_slate_post_tick_callback(tick)
        log("registered slate post tick callback")
    except Exception:
        log("failed to register tick callback: " + traceback.format_exc())
        raise


if __name__ == "__main__":
    main()
