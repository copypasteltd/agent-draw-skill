"""为手绘进度谱写一首 6/8 拍小品。所有音色与空间响应均现场合成。"""

import math
import random
import wave
from bisect import bisect_right
from itertools import pairwise
from pathlib import Path

import numpy as np
from scipy.fft import irfft, rfft


_RATE = 48_000

# 相对主音的半音数。低音独立行进，右边三声部在相邻和弦间尽量保留共同音。
_CHORDS = {
    "I":   (-24, -12, -5,  0, 4),
    "I/E": (-20, -12, -5,  0, 4),
    "ii":  (-22, -15, -7, -3, 0),
    "iii": (-20, -13, -8, -5, 2),
    "IV":  (-19, -12, -7, -3, 0),
    "Vs":  (-17, -10, -5,  0, 5),
    "V":   (-17, -10, -5, -1, 2),
    "vi":  (-15,  -8, -3,  0, 4),
}

# 两个呼应的主题、经过句、暗部的下行变奏和光影段的高音展开。
_PHRASES = (
    (("I", (4, 7, 9, 7)), ("I/E", (4, 2)), ("IV", (0, 4, 7)), ("V", (2,))),
    (("I", (7, 9, 12, 9)), ("iii", (7, 4)), ("IV", (5, 4, 0)), ("Vs", (2, 7))),
    (("IV", (9, 7, 4)), ("I/E", (2, 4)), ("ii", (5, 9, 5, 4)), ("V", (2,))),
    (("vi", (4, 2, 0)), ("iii", (-1, 2, 4)), ("IV", (0, 4, 5)), ("Vs", (2, 0))),
    (("ii", (5, 4, 2)), ("I/E", (0,)), ("IV", (-3, 0, 4)), ("V", (7, 4, 2))),
    (("IV", (9, 12, 14, 12)), ("iii", (11, 7)), ("vi", (9, 7, 12)), ("V", (9, 7))),
    (("vi", (9, 12, 16)), ("I/E", (14, 12, 7)), ("IV", (9, 7, 4)), ("Vs", (5, 2))),
)
_RHYTHMS = {
    1: ((0,),),
    2: ((0, 3), (0, 4), (1, 3)),
    3: ((0, 2, 3), (0, 1, 3), (0, 3, 5)),
    4: ((0, 2, 3, 5), (0, 1, 3, 5)),
}


def _form(seconds, cuts, rng):
    # 短片也写完整终止式。定格太短便提前落主和弦，过长则先作疏朗的尾声。
    hold = min(3.2, seconds * .4, max(1.25, seconds * (1 - cuts[7])))
    count = max(1, round((seconds - hold) / rng.uniform(2.24, 2.57)))
    bars = np.array([rng.uniform(.975, 1.025) for _ in range(count)])
    bars[3::4] *= 1.04
    bars[-1] *= 1.08
    starts = [0., *(np.cumsum(bars) * ((seconds - hold) / bars.sum())), seconds]

    theme = rng.randrange(2)
    choices = ((0, 1, 4), (0, 1, 3), (0, 2, 4), (1, 2, 5),
               (3, 4), (2, 5, 6), (theme, 2, 6), (0, 4))
    score = []
    last = None
    while count - len(score) > 4:
        mid = starts[len(score) + 2] / seconds
        stage = bisect_right(cuts, mid) - 1
        if not score or (stage == 6 and last != theme):
            phrase = theme
        else:
            phrase = rng.choice([p for p in choices[stage] if p != last])
        score.extend(_PHRASES[phrase])
        last = phrase

    left = count - len(score)
    if left == 1:
        score.append(("IV", (0, 7, 5, 2)))
    else:
        opening = ("vi", (4, 7, 9, 7)) if score else _PHRASES[theme][0]
        cadence = [("I/E", (4, 2)), ("IV", (5, 4, 0)), ("V", (7, 4, 2))]
        score.extend([opening, *cadence[1 - left:]])
    score.append(("I", (0,)))
    return starts, score


def _frequency(midi):
    return 440 * 2 ** ((midi - 69) / 12)


def _felt(midi, noise):
    """轻触毡槌：低音余韵更长，弦的高次分音略拉伸且先衰减。"""
    hz = _frequency(midi)
    t = np.arange(4 * _RATE) / _RATE
    phase = math.tau * hz * t
    decay = t * (.82 * (hz / 260) ** .36)
    tone = .24 * np.sin(phase * 1.0014 + .23) * np.exp(-decay)
    for h, level in enumerate((.82, .48, .28, .14, .11, .055, .06, .027, .018), 1):
        ratio = h * (1 + .00009 * (h * h - 1))
        partial = np.sin(phase * ratio + h * .32)
        tone += level * partial * np.exp(-decay * (1 + .48 * (h - 1)))
    hammer = np.convolve(noise.standard_normal(6000), np.hanning(17) / 8, mode="same")
    tone[:len(hammer)] += .12 * hammer * np.exp(-t[:len(hammer)] / .019)
    return tone.astype(np.float32)


def _bow(midi, t, rng):
    phase = math.tau * _frequency(midi) * t
    drift = .31 * np.sin(rng.uniform(2.4, 3.8) * t + rng.random() * math.tau)
    a = phase * .9984 + drift + rng.random() * math.tau
    b = phase * 1.0016 - drift + rng.random() * math.tau
    return (.64 * np.sin(a) + .5 * np.sin(b) + .19 * np.sin(2 * a)
            + .13 * np.sin(3 * b) + .06 * np.sin(4 * a))


def _rise(n):
    return np.sin(np.linspace(0, math.pi / 2, n, dtype=np.float32)) ** 2


def _add(mix, time, tone, gain, pan, attack, release):
    signal = np.array(tone, dtype=np.float32, copy=True)
    signal *= gain
    a = min(len(signal), round(_RATE * attack))
    r = min(len(signal), round(_RATE * release))
    signal[:a] *= _rise(a)
    signal[-r:] *= _rise(r)[::-1]
    pos = round(time * _RATE)
    out = mix[:, pos:pos + len(signal)]
    angle = (pan + 1) * math.pi / 4
    out[0] += math.cos(angle) * signal[:out.shape[1]]
    out[1] += math.sin(angle) * signal[:out.shape[1]]


def _play(mix, starts, score, cuts, rng, noise):
    tonic = rng.choice((58, 60, 62, 63, 65))
    keys = {}

    def piano(start, pitch, length, gain, pan):
        if pitch not in keys:
            keys[pitch] = _felt(tonic + pitch, noise)
        note = keys[pitch][:round(length * _RATE)]
        gain *= rng.uniform(.94, 1.04)
        _add(mix, start, note, gain, pan, rng.uniform(.008, .016), .36)

    # 细分节奏随起稿、草图、勾线、平涂、暗部、光影、精修、定格而改变。
    patterns = (
        ((2, 2), (4, 3)),
        ((1, 1), (3, 2), (4, 3)),
        ((1, 1), (2, 2), (3, 3), (4, 2), (5, 1)),
        ((1, 1), (2, 2), (3, 3), (5, 2)),
        ((1, 1), (3, 2), (5, 1)),
        ((1, 1), (2, 2), (3, 3), (4, 4), (5, 3)),
        ((1, 1), (3, 3), (4, 2)),
        ((2, 1), (3, 2)),
    )
    for i, (chord, melody) in enumerate(score):
        start, end = starts[i:i + 2]
        span = end - start
        pulse = span / 6
        progress = (start + .5 * span) / starts[-1]
        stage = bisect_right(cuts, progress) - 1
        final = i == len(score) - 1
        voices = _CHORDS[chord]
        piano(start, voices[0], span + .29, .61, -.06)

        # 缓入的弓弦比当前小节多留半秒，与下一个和弦交叠。
        pad = np.interp(progress, cuts, (.05, .10, .13, .20, .24, .26, .22, .16, .08))
        t = np.arange(round((span + .52) * _RATE)) / _RATE
        for pitch, pan in zip(voices[2:], (-.56, .48, -.17)):
            tone = _bow(tonic + pitch, t, rng)
            _add(mix, start, tone, pad, pan, .54, .64)

        if final:
            # 终止和弦以琶音轻轻滚开，最后留出完整的共鸣，不再触键。
            roll = ((-12, .30), (-5, .36), (0, .64), (4, .27), (12, .22))
            for k, (pitch, gain) in enumerate(roll, 1):
                piano(start + .043 * k, pitch, span, gain, .1 * k - .2)
            continue

        rhythm = rng.choice(_RHYTHMS[len(melody)])
        for pitch, beat, following in zip(melody, rhythm, (*rhythm[1:], 6)):
            onset = start + pulse * beat + rng.uniform(.012, .034)
            accent = (1., .76, .80, .94, .78, .68)[beat]
            length = pulse * (following - beat) + .33
            piano(onset, pitch, length, .88 * accent, .1 + pitch * .009)

        for beat, index in patterns[stage]:
            pitch = voices[index]
            # 让开正在持续的主旋律，避免同度重击或近距离小二度。
            if abs(pitch - melody[bisect_right(rhythm, beat) - 1]) <= 1:
                continue
            onset = start + beat * pulse + rng.uniform(-.013, .013)
            piano(onset, pitch, min(1.55, end - onset + .32), .32 if beat == 3 else .26, -.32)

        # 光影开始时点亮一个高八度，随后仅在乐句的留白处应答。
        light = cuts[5] * starts[-1]
        if start <= light < end or (stage in (5, 6) and len(melody) <= 2):
            at = light if start <= light < end else start + 4 * pulse
            piano(at, voices[-1] + 12, 1.95, .21, .5)


def _room(mix, noise):
    """双声道早期反射和衰减扩散尾音；逆序叠加卷积，避免读到已处理的湿声。"""
    block = 65_536
    t = np.arange(block) / _RATE
    window = np.exp(-4.8 * t) * np.clip((t - .026) / .035, 0, 1)
    for channel, taps in zip(mix, ((929, 1567, 2671), (1151, 1897, 2489))):
        ir = np.convolve(noise.standard_normal(block), np.hanning(11) / 5, mode="same")
        ir *= .0034 * window
        ir[list(taps)] += (.085, -.057, .04)
        room = rfft(ir.astype(np.float32), 2 * block)
        for start in reversed(range(0, len(channel), block)):
            dry = channel[start:start + block]
            wet = irfft(rfft(dry, 2 * block) * room)
            out = channel[start:start + 2 * block]
            out += wet[:len(out)]


def _master(mix, seconds, cuts):
    # 在控制速率写力度，平滑后再逐秒插值，极短的绘制阶段也不会造成音量跳变。
    marks = np.linspace(0, 1, seconds * 100 + 1)
    levels = np.interp(marks, cuts, (.86, .92, 1., 1.03, .91, 1.07, 1.04, .90, .77))
    levels = np.convolve(np.pad(levels, 15, mode="edge"), np.hanning(31) / 15, mode="valid")
    mix[:, :5760] *= _rise(5760)
    tail = round(_RATE * min(2.1, .15 * seconds))
    mix[:, -tail:] *= _rise(tail)[::-1]
    energy = 0.
    x = np.arange(_RATE) / _RATE
    xp = np.arange(101) / 100
    for i in range(seconds):
        audio = mix[:, i * _RATE:(i + 1) * _RATE]
        audio *= np.interp(x, xp, levels[100 * i:100 * i + 101])
        energy += np.sum(audio * audio, dtype=np.float64)
    peak = max(mix.max(), -mix.min())
    rms = math.sqrt(energy / mix.size)
    # 两声道共用固定增益，保留强弱和声像，给后续有损编码留出峰值余量。
    mix *= min(.105 / rms, .67 / peak)


def make_score(path: Path, seconds: int, seed: int, cuts) -> None:
    """把完整配乐写入新建的双声道 48 kHz PCM16 WAV；不会覆盖已有文件。

    cuts 是起稿、草图、勾线、平涂、暗部、光影、精修、定格、结束的归一化时间。
    """
    if type(seconds) is not int or not 4 <= seconds <= 300:
        raise ValueError("seconds must be an integer in [4, 300]")
    if type(seed) is not int or not 0 <= seed <= 2**31 - 2:
        raise ValueError("seed must be an integer in [0, 2147483646]")
    cuts = tuple(map(float, cuts))
    if (len(cuts) != 9 or cuts[0] != 0 or cuts[-1] != 1
            or not all(a < b for a, b in pairwise(cuts))):
        raise ValueError("cuts must contain nine strictly increasing values from 0 to 1")

    rng = random.Random(seed)
    noise = np.random.default_rng(seed)
    starts, score = _form(seconds, cuts, rng)
    mix = np.zeros((2, seconds * _RATE), dtype=np.float32)
    _play(mix, starts, score, cuts, rng, noise)
    _room(mix, noise)
    _master(mix, seconds, cuts)
    with path.open("xb") as file, wave.open(file, "wb") as wav:
        wav.setparams((2, 2, _RATE, mix.shape[1], "NONE", "not compressed"))
        for start in range(0, mix.shape[1], _RATE):
            chunk = mix[:, start:start + _RATE].T
            wav.writeframesraw(np.rint(chunk * 32767).astype(np.int16).tobytes())
