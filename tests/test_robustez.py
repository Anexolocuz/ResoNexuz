"""Pruebas de robustez: configuración inválida, silencio, framebuffer, reposo y configurador web."""
from __future__ import annotations

import contextlib
import copy
import http.client
import io
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from resonexuz import audio_engine, config, main, shapes, wallpaper, web_ui


def base_cfg() -> dict:
    return config.load_config(config.PKG_DIR / "config.toml")


class TempDirCase(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cfg_p = Path(tmp.name) / "config.toml"
        self.shp_p = Path(tmp.name) / "shapes.json"
        self.err = io.StringIO()
        redirect = contextlib.redirect_stderr(self.err)
        redirect.__enter__()
        self.addCleanup(redirect.__exit__, None, None, None)


class TestConfigInvalida(TempDirCase):
    def test_tipos_incorrectos_usan_el_valor_por_defecto(self) -> None:
        self.cfg_p.write_text(
            '[audio]\nsensitivity = "alta"\nsilence_rms = nan\ngamma = 0.9\n[wallpaper]\nfps = "abc"\n'
            '[quality]\npreset = "low"\nmax_fps = inf\nglow = "false"\n[display]\nmonitor = -3\n', encoding="utf-8")
        cfg = config.load_config(self.cfg_p)
        self.assertEqual(cfg["audio"], {**config.DEFAULTS["audio"], "gamma": 0.9})
        self.assertEqual(cfg["wallpaper"]["fps"], 60)
        self.assertEqual(cfg["quality"]["max_fps"], config.QUALITY_PRESETS["low"]["max_fps"])
        self.assertIs(cfg["quality"]["glow"], False)
        self.assertEqual(cfg["display"]["monitor"], 0)
        self.assertIn("[wallpaper] fps", self.err.getvalue())
        audio_engine.AudioEngine(cfg)

    def test_valores_fuera_de_rango_de_la_web_se_respetan(self) -> None:
        self.cfg_p.write_text("[visual]\nring_size = 3.5\n[wallpaper]\nfps = 12\n", encoding="utf-8")
        cfg = config.load_config(self.cfg_p)
        self.assertEqual((cfg["visual"]["ring_size"], cfg["wallpaper"]["fps"]), (3.5, 12))

    def test_archivo_ilegible_conserva_la_ultima_configuracion(self) -> None:
        good = base_cfg()
        good["visual"]["ring_size"] = 1.7
        for data in (b"[audio\nroto", b'[color]\nharmony = "\xff\xfe"\n'):
            self.cfg_p.write_bytes(data)
            self.assertEqual(config.load_config(self.cfg_p), config.DEFAULTS)
            self.assertIs(config.load_config(self.cfg_p, fallback=good), good)
        for data in (b"{roto", b"\xff\xfe"):
            self.shp_p.write_bytes(data)
            self.assertEqual(len(shapes.load_shapes(self.shp_p)["levels"]), 3)
            marker = {"levels": []}
            self.assertIs(shapes.load_shapes(self.shp_p, fallback=marker), marker)

    def test_shapes_con_valores_imposibles(self) -> None:
        level = {"id": None, "rot_dir": "x", "scale": None, "rot_speed": "NaN", "echo_amp": [], "mode": [],
                 "custom_points": 5}
        self.shp_p.write_text(json.dumps({"guide_inner": None, "guide_outer": "x", "levels": [
            level, {"mode": "custom", "custom_points": [[None, 1], ["a", "b"], [0.5, 9]]}]}), encoding="utf-8")
        got, dflt = shapes.load_shapes(self.shp_p), shapes._default_shapes()
        self.assertEqual(got["guide_inner"], dflt["guide_inner"])
        self.assertEqual(got["levels"][0]["scale"], dflt["levels"][0]["scale"])
        self.assertEqual(got["levels"][1]["custom_points"], [[0.0, 1.0], [0.0, 0.0], [0.5, 1.0]])
        for lvl in got["levels"]:
            self.assertTrue(np.all(np.isfinite(shapes.build_level_sdf(lvl, got["guide_inner"], got["guide_outer"]))))

    def test_serializar_textos_con_comillas(self) -> None:
        cfg = base_cfg()
        cfg["color"]["idle_color"] = 'a"b\\c\n[audio]'
        self.cfg_p.write_text(config.serialize_toml(cfg), encoding="utf-8")
        self.assertEqual(config.load_config(self.cfg_p), cfg)


class TestAudio(unittest.TestCase):
    def test_silencio_sin_fft_da_el_mismo_resultado(self) -> None:
        rng = np.random.default_rng(7)
        cfg = base_cfg()
        cfg["audio"]["silence_rms"] = 0.004
        fast, full = audio_engine.AudioEngine(cfg), audio_engine.AudioEngine(cfg)
        full._process_silence = lambda _s: False
        blocks = [audio_engine.demo_block_stereo(i, rng) for i in range(12)]
        for amp in (0.0, 1e-5, 1e-3, 3.9e-3, 6e-3, 0.0):
            blocks += [(rng.uniform(-amp, amp, audio_engine.CHUNK * 2)).astype(np.float32) for _ in range(40)]
        blocks += [audio_engine.demo_block_stereo(i, rng) for i in range(12)]
        with mock.patch.object(np.fft, "rfft", wraps=np.fft.rfft) as fft:
            for block in blocks:
                before = fft.call_count
                fast.process_block(block)
                skipped = fft.call_count == before
                full.process_block(block)
                if not block.any():
                    self.assertTrue(skipped)
                np.testing.assert_array_equal(fast._target_l, full._target_l)
                np.testing.assert_array_equal(fast._target_r, full._target_r)
                self.assertEqual((fast.agc, fast._silent_blocks, fast._balance_target),
                                 (full.agc, full._silent_blocks, full._balance_target))
                self.assertAlmostEqual(fast.rms, full.rms, places=9)
                self.assertEqual(fast.dynamics.snapshot(0.0), full.dynamics.snapshot(0.0))

    def test_recarga_aplica_picos_y_color_sin_perder_historial(self) -> None:
        eng = audio_engine.AudioEngine(base_cfg())
        rng = np.random.default_rng(1)
        for i in range(20):
            eng.process_block(audio_engine.demo_block_stereo(i, rng))
        hist, hue = eng.dynamics._hist.copy(), eng.dynamics.base_hue
        cfg = copy.deepcopy(base_cfg())
        cfg["peaks"]["primary_ratio"] = 2.0
        cfg["color"].update(tone_influence=0.4, history_seconds=60.0)
        eng.update_config(cfg)
        self.assertEqual(eng.dynamics.primary_ratio, 2.0)
        self.assertEqual(eng.dynamics.tone_influence, 0.4)
        self.assertEqual(eng.dynamics._hist_decay, audio_engine.AudioEngine(cfg).dynamics._hist_decay)
        np.testing.assert_array_equal(eng.dynamics._hist, hist)
        self.assertEqual(eng.dynamics.base_hue, hue)

    def test_parec_que_no_arranca_se_reintenta(self) -> None:
        eng = audio_engine.AudioEngine(base_cfg())
        eng._running = True
        attempts = []

        def popen(*_a, **_k):
            attempts.append(1)
            if len(attempts) == 3:
                eng._running = False
            raise OSError("sin recursos")

        with mock.patch.object(audio_engine.subprocess, "Popen", popen), \
                mock.patch.object(audio_engine.time, "sleep"), contextlib.redirect_stderr(io.StringIO()) as err:
            eng._capture_parec()
        self.assertEqual(len(attempts), 3)
        self.assertEqual(err.getvalue().count("No se pudo ejecutar parec"), 1)


class TestRender(unittest.TestCase):
    def test_framebuffer_se_detecta_solo_al_cambiar_de_tamano(self) -> None:
        ctx, cache = mock.Mock(), wallpaper.FramebufferCache()
        ctx.detect_framebuffer.side_effect = lambda: object()
        first = cache.get(ctx, 100, 50)
        for _ in range(500):
            self.assertIs(cache.get(ctx, 100, 50), first)
        self.assertEqual(ctx.detect_framebuffer.call_count, 1)
        self.assertIsNot(cache.get(ctx, 200, 50), first)
        cache.clear()
        cache.get(ctx, 200, 50)
        self.assertEqual(ctx.detect_framebuffer.call_count, 3)

    def test_fps_en_reposo_no_supera_el_maximo(self) -> None:
        cfg = {"quality": {"idle_fps": 60, "max_fps": 24}, "wallpaper": {"fps": 60}}
        self.assertEqual(main._target_fps(cfg, False, 1.0), 24)
        self.assertEqual(main._target_fps({"quality": {"idle_fps": 20, "max_fps": 0}}, False, 1.0), 20)
        self.assertEqual(main._target_fps(cfg, True, 0.0), 24)


class TestWeb(TempDirCase):
    def setUp(self) -> None:
        super().setUp()
        self.srv = web_ui.make_server("127.0.0.1", 0, self.cfg_p, self.shp_p)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)

    def request(self, method: str, path: str, body: bytes | None = None, **headers: str) -> tuple[int, bytes]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            conn.request(method, path, body, {"X-ResoNexuz": "1", **{k.replace("_", "-"): v for k, v in headers.items()}})
            res = conn.getresponse()
            return res.status, res.read()
        finally:
            conn.close()

    def test_datos_invalidos_no_dicen_guardado(self) -> None:
        self.assertEqual(self.request("POST", "/api/config", b"{roto")[0], 400)
        self.assertEqual(self.request("POST", "/api/config", b"")[0], 400)
        self.assertEqual(self.request("POST", "/api/config", None, Content_Length="-5")[0], 400)
        self.assertEqual(self.request("POST", "/api/config", None, Content_Length="999999")[0], 413)
        self.assertFalse(self.cfg_p.exists() or self.shp_p.exists())

    def test_puntos_que_no_son_lista(self) -> None:
        body = json.dumps({"shapes": {"levels": [{"custom_points": {"a": 1}}, {"custom_points": 5}]}}).encode()
        status, res = self.request("POST", "/api/config", body)
        self.assertEqual((status, json.loads(res)["ok"]), (200, True))

    def test_host_ajeno_rechazado(self) -> None:
        for method, path in (("GET", "/api/state"), ("POST", "/api/config")):
            self.assertEqual(self.request(method, path, b"{}", Host=f"atacante.example:{self.port}")[0], 403)
        for host in ("127.0.0.1:8765", "localhost", "[::1]:8765", "192.0.2.7:8765", "mi-equipo", "mi-equipo.local"):
            self.assertEqual(self.request("GET", "/api/state", Host=host)[0], 200, host)
        with mock.patch.dict(os.environ, {"RESONEXUZ_ALLOWED_HOSTS": "visual.example, otro.example"}):
            self.assertEqual(self.request("GET", "/api/state", Host="visual.example")[0], 200)

    def test_puerto_ocupado_da_error_claro(self) -> None:
        with mock.patch.object(web_ui, "make_server", side_effect=OSError("en uso")):
            self.assertEqual(web_ui.serve_ui(port=self.port, open_browser=False), 1)
        self.assertIn("No se pudo abrir", self.err.getvalue())


if __name__ == "__main__":
    unittest.main()
