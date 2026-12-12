"""Pruebas del audio (Etapa 7): síntesis procedural, gestor y su integración en el juego."""
import numpy as np
import pygame
import pytest

import audio
import settings as S
from input_state import InputState

DT = 1 / S.PHYSICS_HZ


def test_every_sound_effect_is_finite_and_audible():
    sfx = audio.build_sfx()
    expected = {"step0", "step1", "jump", "land", "collect", "helium", "sell", "buy", "error", "damage",
                "death", "respawn", "takeoff", "landing", "thunder", "dock", "discover", "shard",
                "loop_engine", "loop_jet", "loop_wind", "loop_heat"}
    assert expected <= set(sfx)
    for name, wave in sfx.items():
        assert wave.size > 0, name
        assert np.isfinite(wave).all(), name
        peak = float(np.abs(wave).max())
        assert 0.05 < peak <= 1.0, (name, peak)


@pytest.mark.parametrize("key", sorted(audio.TRACKS))
def test_music_tracks_are_stereo_loops(key):
    t = audio.build_track(key)
    assert t.ndim == 2 and t.shape[1] == 2 and t.shape[0] > audio.RATE * 4
    assert np.isfinite(t).all() and 0.05 < float(np.abs(t).max()) <= 1.0
    # Bucle sin clic: el final enlaza con el principio.
    assert float(np.abs(t[-1] - t[0]).max()) < 0.1


def test_tracks_differ_by_environment():
    a, b = audio.build_track("surface"), audio.build_track("gas")
    n = min(len(a), len(b))
    assert not np.allclose(a[:n], b[:n])


def test_disabled_manager_is_harmless_and_records_history():
    m = audio.AudioManager(enabled=False)
    assert not m.enabled
    assert m.play("jump") is False
    m.loop("engine", 0.8)
    assert m.set_environment("space") is True and m.environment == "space"
    m.set_volumes(0.5, 0.5, 0.5)
    m.stop_all()
    assert m.played == ["jump"]


def test_manager_plays_and_switches_music_with_mixer():
    pygame.init()
    m = audio.AudioManager()
    if not m.enabled:
        pytest.skip("sin mezclador de audio")
    assert m.play("collect", 0.5, 0.2)
    assert m.play("collect") is False            # antirrebote del mismo efecto
    m.update(0.1)
    assert m.play("collect")
    assert m.set_environment("surface") and not m.set_environment("surface")
    assert m.set_environment("gas") and "gas" in m.tracks
    m.loop("engine", 0.7)
    assert m._loop_ch["loop_engine"].get_busy()
    m.loop("engine", 0.0)
    m.set_volumes(master=2.0)
    assert m.master == 1.0
    m.stop_all()


@pytest.fixture(scope="module")
def game():
    from game import Game
    g = Game(scale=1)
    yield g
    pygame.quit()


def test_game_events_produce_sounds_and_music(game):
    g = game
    g.frame(1 / 60)
    assert g.audio.environment == "surface"
    g.audio.played.clear()
    # Caminar hace sonar pasos; saltar y aterrizar también.
    for _ in range(240):
        g.step(DT, InputState(right=True))
        g.audio.update(DT)
    assert any(n.startswith("step") for n in g.audio.played)
    g.audio.played.clear()
    g.step(DT, InputState(jump_held=True, jump_pressed=True))
    for _ in range(360):
        g.step(DT, InputState())
        g.audio.update(DT)
        if "land" in g.audio.played:
            break
    assert "jump" in g.audio.played and "land" in g.audio.played


def test_ship_trip_sounds_and_space_music(game):
    g = game
    sh = g.ship
    g.player.spawn_on(sh.planet, sh.angle - sh.facing * 18 / sh.planet.radius)
    for _ in range(30):
        g.step(DT, InputState())
    g.audio.played.clear()
    assert g.interact() == "board"
    assert "ui_open" in g.audio.played
    titan = g.world.by_name["TITAN"]
    assert g.launch_ship(titan) == "ok"
    g.close_ui()
    seen = set()
    t = 0.0
    while g.boarded and t < 90:
        g.frame(1 / 60)                         # el bucle real: cámara, simulación y audio
        t += 1 / 60
        if g.ship.state == "cruise":
            seen.add(g.audio_environment())
    assert "space" in seen
    assert {"takeoff", "landing", "land"} <= set(g.audio.played)


def test_station_music_and_trade_sound(game):
    from ui import StationUI
    g = game
    st = g.world.stations[0]
    g.open_ui(StationUI(g, st))
    assert g.audio_environment() == "station"
    g.on_trade("sell", 1)
    assert "sell" in g.audio.played
    g.close_ui()
    assert "ui_close" in g.audio.played


def test_gas_dive_uses_gas_music_and_wind(game):
    g = game
    nimbus = g.world.by_name["NIMBUS"]
    g.player.pos = nimbus.center + pygame.math.Vector2(0, -(nimbus.radius - 80))
    g.player.vel = pygame.math.Vector2()
    g.player.planet = None
    for _ in range(5):
        g.step(DT, InputState())
    assert g.player.in_gas is nimbus
    assert g.audio_environment() == "gas"
    g.update_audio(DT)
    assert g.audio.loops["loop_wind"] > 0.2
