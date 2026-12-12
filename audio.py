"""Gestor de audio centralizado: efectos y música, todo sintetizado por código.

No se carga ningún archivo de sonido: cada efecto es una forma de onda
generada con NumPy (osciladores, ruido filtrado, envolventes) y la música es
generativa (acordes, arpegios y bajos sobre escalas distintas por entorno),
así que todo el audio es original.

* AudioManager.play(nombre, volumen, pan): efecto puntual (con límite de
  repetición para no saturar).
* AudioManager.loop(nombre, nivel): sonidos continuos (motor de la nave,
  propulsores, viento) cuyo volumen se ajusta cada frame; nivel 0 los apaga.
* AudioManager.set_environment(env): cambia la música con un fundido cruzado
  entre dos canales dedicados ("surface", "space", "gas", "station",
  "danger", "outer", o None para silencio).
* Volúmenes maestro / efectos / música configurables (y persistentes desde el
  menú de ajustes).

Si pygame.mixer no puede iniciarse (sin tarjeta de sonido, entornos de
prueba), el gestor queda desactivado y todas las llamadas son inocuas.
"""
from __future__ import annotations

import math

import numpy as np
import pygame

RATE = 22050
TAU = math.tau

# Afinación: frecuencia de una nota MIDI.


def midi(n: float) -> float:
    return 440.0 * 2.0 ** ((n - 69) / 12.0)


# ---------------------------------------------------------------------------
# Síntesis
# ---------------------------------------------------------------------------
def _t(dur: float) -> np.ndarray:
    return np.arange(int(dur * RATE), dtype=np.float32) / RATE


def _env(n: int, attack: float = 0.005, release: float = 0.1, sustain: float = 1.0) -> np.ndarray:
    """Envolvente lineal ataque / sostenido / caída (en segundos)."""
    e = np.full(n, sustain, dtype=np.float32)
    a = max(1, int(attack * RATE))
    r = max(1, int(release * RATE))
    a = min(a, n)
    e[:a] = np.linspace(0, sustain, a)
    r = min(r, n - a) if n - a > 0 else 0
    if r > 0:
        e[n - r:] *= np.linspace(1, 0, r)
    return e


def _decay(n: int, k: float) -> np.ndarray:
    return np.exp(-np.arange(n, dtype=np.float32) / RATE * k)


def _noise(n: int, seed: int = 1) -> np.ndarray:
    return np.random.default_rng(seed).uniform(-1, 1, n).astype(np.float32)


def _lowpass(x: np.ndarray, cutoff: float) -> np.ndarray:
    """Paso bajo de un polo, y[n] = (1-a)·x[n] + a·y[n-1], vectorizado por bloques.

    Cada bloque se resuelve con una suma acumulada escalada por a^k; el tamaño
    del bloque se limita para que a^k no se salga del rango de float64."""
    a = math.exp(-TAU * cutoff / RATE)
    b = 1.0 - a
    if a <= 1e-9:
        return x.astype(np.float32)
    block = max(16, min(8192, int(600.0 / -math.log(a))))
    out = np.empty(len(x), dtype=np.float32)
    acc = 0.0
    for i in range(0, len(x), block):
        seg = x[i:i + block].astype(np.float64)
        pw = a ** np.arange(1, len(seg) + 1, dtype=np.float64)       # a^(k+1)
        y = pw * (acc + np.cumsum(b * seg / pw))
        out[i:i + len(seg)] = y
        acc = float(y[-1])
    return out


def _osc(freq, t: np.ndarray, kind: str = "sine") -> np.ndarray:
    ph = TAU * np.cumsum(np.broadcast_to(freq, t.shape)) / RATE if np.ndim(freq) else TAU * freq * t
    if kind == "sine":
        return np.sin(ph).astype(np.float32)
    if kind == "tri":
        return (2 / math.pi * np.arcsin(np.sin(ph))).astype(np.float32)
    if kind == "square":
        return np.sign(np.sin(ph)).astype(np.float32) * 0.6
    if kind == "saw":
        return (2 * ((ph / TAU) % 1.0) - 1).astype(np.float32) * 0.7
    raise ValueError(kind)


def _sweep(f0: float, f1: float, dur: float, kind: str = "sine") -> np.ndarray:
    t = _t(dur)
    f = np.geomspace(max(f0, 1), max(f1, 1), len(t)).astype(np.float32)
    return _osc(f, t, kind)


def _norm(x: np.ndarray, peak: float = 0.8) -> np.ndarray:
    m = float(np.max(np.abs(x))) or 1.0
    return (x / m * peak).astype(np.float32)


def _mix(*parts) -> np.ndarray:
    n = max(len(p) for p in parts)
    out = np.zeros(n, dtype=np.float32)
    for p in parts:
        out[:len(p)] += p
    return out


def _seq(notes, dur_each: float, kind="tri", decay=8.0, gap=0.0) -> np.ndarray:
    out = []
    for n in notes:
        t = _t(dur_each)
        tone = _osc(midi(n), t, kind) * _decay(len(t), decay) * _env(len(t), 0.003, 0.02)
        out.append(tone)
        if gap:
            out.append(np.zeros(int(gap * RATE), dtype=np.float32))
    return np.concatenate(out)


def build_sfx() -> dict[str, np.ndarray]:
    """Todos los efectos (mono, float32 en -1..1)."""
    s: dict[str, np.ndarray] = {}
    n = lambda d: int(d * RATE)  # noqa: E731
    # Pasos: golpe de ruido filtrado muy corto.
    for i, cut in enumerate((900, 1300)):
        x = _lowpass(_noise(n(0.06), 10 + i), cut) * _decay(n(0.06), 70)
        s[f"step{i}"] = _norm(x, 0.35)
    s["jump"] = _norm(_sweep(220, 520, 0.14, "tri") * _env(n(0.14), 0.004, 0.06), 0.4)
    s["land"] = _norm(_mix(_lowpass(_noise(n(0.12), 3), 500) * _decay(n(0.12), 30),
                           _sweep(140, 60, 0.12) * _decay(n(0.12), 25) * 0.8), 0.5)
    s["swim"] = _norm(_mix(*[np.pad(_sweep(300 + 80 * k, 900 + 100 * k, 0.05) * _decay(n(0.05), 50),
                                    (n(0.03 * k), 0)) for k in range(3)]), 0.3)
    s["collect"] = _norm(_seq([84, 88, 91], 0.07, "sine", 18), 0.45)
    s["helium"] = _norm(_mix(_seq([79, 86, 91, 98], 0.06, "sine", 14),
                             _lowpass(_noise(n(0.3), 4), 3000) * _decay(n(0.3), 9) * 0.3), 0.45)
    s["sell"] = _norm(_mix(_seq([88, 95], 0.09, "square", 14), np.pad(_seq([100], 0.25, "sine", 9), (n(0.12), 0))),
                      0.45)
    s["buy"] = _norm(_mix(_seq([72], 0.5, "tri", 4), _seq([76], 0.5, "tri", 4), _seq([79], 0.5, "tri", 4),
                          np.pad(_seq([84], 0.4, "sine", 5), (n(0.1), 0))), 0.5)
    s["ui_move"] = _norm(_osc(1600, _t(0.025), "square") * _decay(n(0.025), 120), 0.18)
    s["ui_open"] = _norm(_sweep(500, 1300, 0.09, "tri") * _env(n(0.09), 0.003, 0.04), 0.3)
    s["ui_close"] = _norm(_sweep(1100, 450, 0.08, "tri") * _env(n(0.08), 0.003, 0.04), 0.3)
    s["error"] = _norm(_osc(140, _t(0.18), "square") * _env(n(0.18), 0.005, 0.05), 0.35)
    s["damage"] = _norm(_mix(_lowpass(_noise(n(0.15), 6), 1800) * _decay(n(0.15), 22),
                             _sweep(300, 90, 0.15, "square") * _decay(n(0.15), 18) * 0.5), 0.5)
    s["death"] = _norm(_mix(_sweep(600, 50, 1.1, "saw") * _env(n(1.1), 0.01, 0.4),
                            _lowpass(_noise(n(1.1), 7), 600) * _decay(n(1.1), 3) * 0.6), 0.55)
    s["respawn"] = _norm(_mix(_seq([67, 71, 74, 79], 0.09, "tri", 7),
                              _sweep(200, 800, 0.4, "sine") * _env(n(0.4), 0.05, 0.2) * 0.4), 0.45)
    s["plug"] = _norm(_mix(_lowpass(_noise(n(0.04), 8), 4000) * _decay(n(0.04), 90),
                           _seq([88], 0.12, "sine", 25)), 0.35)
    s["unplug"] = _norm(_mix(_lowpass(_noise(n(0.05), 9), 3000) * _decay(n(0.05), 80),
                             _seq([76], 0.1, "sine", 25)), 0.35)
    # Cable de carga (Etapa 15): carraca del carrete, conexión lista, tensión y batería llena.
    s["reel"] = _norm(_lowpass(_noise(n(0.03), 31), 5000) * _decay(n(0.03), 140), 0.2)
    s["charge_ready"] = _norm(_seq([72, 79], 0.08, "sine", 14), 0.3)
    s["tension"] = _norm(_osc(220, _t(0.09), "square") * _env(n(0.09), 0.004, 0.04), 0.25)
    s["charge_full"] = _norm(_seq([76, 81, 88], 0.09, "tri", 10), 0.3)
    s["upgrade"] = _norm(_mix(_seq([67, 72, 79, 84], 0.07, "tri", 9),
                              _sweep(400, 1600, 0.3, "sine") * _env(n(0.3), 0.02, 0.15) * 0.3), 0.4)
    s["throw"] = _norm(_lowpass(_noise(n(0.18), 11), 1600) * _env(n(0.18), 0.05, 0.1) *
                       np.linspace(0.3, 1, n(0.18)), 0.35)
    s["impact"] = _norm(_mix(_lowpass(_noise(n(0.2), 12), 900) * _decay(n(0.2), 18),
                             _sweep(110, 50, 0.2) * _decay(n(0.2), 14)), 0.45)
    s["splash"] = _norm(_lowpass(_noise(n(0.35), 13), 2500) * _decay(n(0.35), 9), 0.35)
    s["sizzle"] = _norm(_noise(n(0.5), 14) * _decay(n(0.5), 6) * 0.6, 0.3)
    s["geyser"] = _norm(_lowpass(_noise(n(0.9), 15), 1200) * _env(n(0.9), 0.05, 0.6), 0.45)
    s["takeoff"] = _norm(_mix(_lowpass(_noise(n(2.2), 16), 380) * _env(n(2.2), 0.4, 0.8),
                              _sweep(55, 140, 2.2, "saw") * _env(n(2.2), 0.4, 0.8) * 0.5), 0.6)
    s["landing"] = _norm(_mix(_lowpass(_noise(n(2.0), 17), 350) * _env(n(2.0), 0.2, 1.0),
                              _sweep(130, 50, 2.0, "saw") * _env(n(2.0), 0.2, 1.0) * 0.5), 0.55)
    s["thunder"] = _norm(_mix(_lowpass(_noise(n(0.06), 18), 6000) * _decay(n(0.06), 40),
                              np.pad(_lowpass(_noise(n(1.6), 19), 220) * _decay(n(1.6), 2.2), (n(0.04), 0))), 0.65)
    s["dock"] = _norm(_mix(_seq([60, 67], 0.15, "tri", 8), _lowpass(_noise(n(0.2), 20), 900) * _decay(n(0.2), 15)),
                      0.45)
    s["discover"] = _norm(_seq([72, 76, 79, 84, 88], 0.11, "tri", 5), 0.45)
    s["shard"] = _norm(_mix(_seq([91, 95, 98, 103], 0.07, "sine", 10), _seq([79], 0.4, "sine", 4) * 0.5), 0.45)
    # Bucles (se reproducen en canales dedicados con volumen variable).
    s["loop_engine"] = _norm(_mix(_lowpass(_noise(n(2.0), 21), 260),
                                  _osc(48, _t(2.0), "saw") * 0.35, _osc(96.5, _t(2.0), "tri") * 0.15), 0.5)
    s["loop_jet"] = _norm(_lowpass(_noise(n(1.5), 22), 1400), 0.4)
    s["loop_wind"] = _norm(_lowpass(_noise(n(4.0), 23), 420) * (0.75 + 0.25 * np.sin(_t(4.0) * TAU * 0.5)), 0.4)
    s["loop_heat"] = _norm(_lowpass(_noise(n(2.0), 24), 160) + _osc(41, _t(2.0), "sine") * 0.6, 0.45)
    for k in ("loop_engine", "loop_jet", "loop_wind", "loop_heat"):
        s[k] = _seamless(s[k])
    return s


def _seamless(x: np.ndarray, fade: float = 0.08) -> np.ndarray:
    """Suaviza la unión inicio/fin de un bucle (fundido cruzado de sus extremos)."""
    k = int(fade * RATE)
    if len(x) < 3 * k:
        return x
    head, tail = x[:k].copy(), x[-k:]
    w = np.linspace(0, 1, k, dtype=np.float32)
    out = x[k:].copy()
    out[-k:] = tail * (1 - w) + head * w
    return out


# ---------------------------------------------------------------------------
# Música generativa
# ---------------------------------------------------------------------------
TRACKS = {
    #          raíz, escala (semitonos), progresión (grados), tempo, timbre del arpegio, carácter
    "surface": (57, (0, 2, 4, 7, 9), (0, 3, 4, 2), 92, "tri", "warm"),
    "space": (50, (0, 2, 3, 7, 10), (0, 4, 3, 1), 60, "sine", "sparse"),
    "gas": (45, (0, 1, 5, 7, 8), (0, 1, 3, 1), 54, "sine", "drone"),
    "station": (60, (0, 2, 4, 7, 9, 11), (0, 4, 5, 3), 104, "square", "light"),
    "outer": (52, (0, 3, 5, 7, 10), (0, 2, 4, 3), 70, "tri", "sparse"),
    "danger": (48, (0, 1, 3, 6, 7), (0, 1, 0, 3), 120, "saw", "tense"),
}


def build_track(key: str, seed: int = 3, bars: int = 8) -> np.ndarray:
    """Una pieza en bucle (estéreo, float32) para un entorno."""
    root, scale, prog, bpm, timbre, mood = TRACKS[key]
    rng = np.random.default_rng(seed + sum(map(ord, key)))
    beat = 60.0 / bpm
    bar = beat * 4
    total = int(bar * bars * RATE)
    L = np.zeros(total, dtype=np.float32)
    R = np.zeros(total, dtype=np.float32)

    def deg(d, octave=0):
        o, i = divmod(d, len(scale))
        return root + scale[i] + 12 * (o + octave)

    def add(buf, start, sig, gain):
        i = int(start * RATE)
        j = min(total, i + len(sig))
        if i < total:
            buf[i:j] += sig[:j - i] * gain

    for b in range(bars):
        d = prog[b % len(prog)]
        t0 = b * bar
        # Colchón: acorde de tres notas con ataque lento.
        dur = bar * 1.05
        tt = _t(dur)
        pad = np.zeros(len(tt), dtype=np.float32)
        for k, iv in enumerate((0, 2, 4)):
            f = midi(deg(d + iv, 0))
            pad += _osc(f, tt, "sine") + 0.3 * _osc(f * 2.002, tt, "sine")
        pad *= _env(len(tt), bar * 0.35, bar * 0.4) * 0.12
        add(L, t0, pad, 1.0)
        add(R, t0, pad, 0.9)
        # Bajo.
        if mood != "sparse":
            bt = _t(beat * (2 if mood != "tense" else 1))
            bass = _osc(midi(deg(d, -2)), bt, "tri") * _decay(len(bt), 3.5) * _env(len(bt), 0.01, 0.1) * 0.22
            for k in range(2 if mood != "tense" else 4):
                add(L, t0 + k * (bar / (2 if mood != "tense" else 4)), bass, 1.0)
                add(R, t0 + k * (bar / (2 if mood != "tense" else 4)), bass, 1.0)
        # Arpegio / melodía.
        steps = {"warm": 8, "light": 8, "sparse": 4, "drone": 2, "tense": 16}[mood]
        for k in range(steps):
            if mood == "sparse" and rng.random() < 0.45:
                continue
            note = deg(d + int(rng.choice((0, 2, 4, 5, 7))), 1)
            nt = _t(beat * 1.5)
            g = 0.07 if timbre in ("square", "saw") else 0.1
            tone = _osc(midi(note), nt, timbre) * _decay(len(nt), 5.0) * _env(len(nt), 0.004, 0.05) * g
            pan = rng.uniform(0.3, 0.7)
            add(L, t0 + k * bar / steps, tone, 1 - pan)
            add(R, t0 + k * bar / steps, tone, pan)
        if mood == "drone":
            dt = _t(bar)
            drone = _lowpass(_noise(len(dt), b + 40), 180) * 0.25 + _osc(midi(root - 12), dt, "sine") * 0.15
            add(L, t0, drone, 1.0)
            add(R, t0, drone, 1.0)
    # Eco sencillo para dar espacio.
    d = int(beat * 0.75 * RATE)
    L[d:] += L[:-d] * 0.28
    R[d:] += R[:-d] * 0.28
    st = np.stack([L, R], axis=1)
    st = st / max(1e-6, float(np.abs(st).max())) * 0.55
    # Unión del bucle sin chasquido.
    k = int(0.05 * RATE)
    st[:k] *= np.linspace(0, 1, k)[:, None]
    st[-k:] *= np.linspace(1, 0, k)[:, None]
    return st.astype(np.float32)


# ---------------------------------------------------------------------------
# Gestor
# ---------------------------------------------------------------------------
class AudioManager:
    MUSIC_FADE_MS = 2200
    MIN_REPEAT = 0.045       # s mínimos entre dos reproducciones del mismo efecto

    def __init__(self, enabled: bool = True, master: float = 0.8, sfx: float = 0.8, music: float = 0.55):
        self.master = master
        self.sfx_volume = sfx
        self.music_volume = music
        self.enabled = False
        self.sounds: dict[str, pygame.mixer.Sound] = {}
        self.tracks: dict[str, pygame.mixer.Sound] = {}
        self.loops: dict[str, tuple] = {}
        self.environment = None
        self.last_play: dict[str, float] = {}
        self.clock = 0.0
        self.played: list[str] = []          # historial (útil para pruebas)
        self.music_ch = []
        self.active_music = 0
        if not enabled:
            return
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=RATE, size=-16, channels=2, buffer=1024)
            init = pygame.mixer.get_init()
            if init is None:
                return
            self.freq, _, self.channels = init
            pygame.mixer.set_num_channels(24)
            pygame.mixer.set_reserved(6)        # 2 música + 4 bucles
            self.music_ch = [pygame.mixer.Channel(0), pygame.mixer.Channel(1)]
            self._loop_ch = {k: pygame.mixer.Channel(2 + i)
                             for i, k in enumerate(("loop_engine", "loop_jet", "loop_wind", "loop_heat"))}
            for name, wave in build_sfx().items():
                self.sounds[name] = self._make(wave)
            self.enabled = True
        except (pygame.error, ValueError, TypeError):
            self.enabled = False

    # ------------------------------------------------------------------
    def _make(self, wave: np.ndarray) -> pygame.mixer.Sound:
        if wave.ndim == 1:
            wave = np.stack([wave, wave], axis=1)
        if self.freq != RATE:
            idx = (np.arange(int(len(wave) * self.freq / RATE)) * RATE / self.freq).astype(np.int64)
            wave = wave[np.minimum(idx, len(wave) - 1)]
        if self.channels == 1:
            wave = wave.mean(axis=1, keepdims=True)
        elif self.channels > 2:
            wave = np.concatenate([wave, np.zeros((len(wave), self.channels - 2), dtype=np.float32)], axis=1)
        data = np.ascontiguousarray((np.clip(wave, -1, 1) * 32767).astype(np.int16))
        return pygame.sndarray.make_sound(data)

    def _track(self, key: str):
        snd = self.tracks.get(key)
        if snd is None and key in TRACKS:
            snd = self._make(build_track(key))
            self.tracks[key] = snd
        return snd

    # ------------------------------------------------------------------
    def set_volumes(self, master: float | None = None, sfx: float | None = None, music: float | None = None) -> None:
        if master is not None:
            self.master = max(0.0, min(1.0, master))
        if sfx is not None:
            self.sfx_volume = max(0.0, min(1.0, sfx))
        if music is not None:
            self.music_volume = max(0.0, min(1.0, music))
        if self.enabled and self.music_ch:
            self.music_ch[self.active_music].set_volume(self.master * self.music_volume)

    def update(self, dt: float) -> None:
        self.clock += dt

    def play(self, name: str, volume: float = 1.0, pan: float = 0.5) -> bool:
        """Efecto puntual. pan: 0 izquierda .. 1 derecha. Devuelve si sonó."""
        last = self.last_play.get(name, -1.0)
        if self.clock - last < self.MIN_REPEAT:
            return False
        self.last_play[name] = self.clock
        self.played.append(name)
        if len(self.played) > 200:
            del self.played[:100]
        if not self.enabled:
            return False
        snd = self.sounds.get(name)
        if snd is None:
            return False
        ch = snd.play()
        if ch is not None:
            v = max(0.0, min(1.0, volume * self.master * self.sfx_volume))
            pan = max(0.0, min(1.0, pan))
            ch.set_volume(v * min(1.0, 2 * (1 - pan)), v * min(1.0, 2 * pan))
        return True

    def loop(self, name: str, level: float) -> None:
        """Sonido continuo con volumen 'level' (0 lo detiene)."""
        key = "loop_" + name
        self.loops[key] = level
        if not self.enabled or key not in self.sounds:
            return
        ch = self._loop_ch[key]
        v = max(0.0, min(1.0, level)) * self.master * self.sfx_volume
        if v <= 0.001:
            if ch.get_busy():
                ch.fadeout(150)
            return
        if not ch.get_busy():
            ch.play(self.sounds[key], loops=-1, fade_ms=120)
        ch.set_volume(v)

    def set_environment(self, env: str | None) -> bool:
        """Cambia la música del entorno con fundido cruzado. Devuelve si hubo cambio."""
        if env == self.environment:
            return False
        self.environment = env
        if not self.enabled:
            return True
        old = self.music_ch[self.active_music]
        old.fadeout(self.MUSIC_FADE_MS)
        if env is None:
            return True
        self.active_music = 1 - self.active_music
        ch = self.music_ch[self.active_music]
        snd = self._track(env)
        if snd is not None:
            ch.set_volume(self.master * self.music_volume)
            ch.play(snd, loops=-1, fade_ms=self.MUSIC_FADE_MS)
        return True

    def stop_all(self) -> None:
        if self.enabled:
            pygame.mixer.stop()
        self.environment = None
