"""Offline audit of the delivered MP4. Only selected frames cross the RGB pipe."""
import json
import math
import subprocess as sp
from contextlib import contextmanager
from fractions import Fraction
from tempfile import TemporaryFile

from core import dump, need, sha, sheet, size
import numpy as np
from PIL import Image, ImageChops, ImageStat


def _probe(source, report):
    fields = ('format=format_name,start_time,duration:stream=codec_type,codec_name,'
              'width,height,pix_fmt,color_space,r_frame_rate,avg_frame_rate,nb_frames,'
              'start_time,duration,sample_rate,channels:stream_side_data=rotation')
    cmd = ['ffprobe', '-v', 'error', '-show_entries', fields, '-of', 'json', *source]
    result = sp.run(cmd, capture_output=True)
    need(not result.returncode and not result.stderr,
         'ffprobe: ' + result.stderr[:3000].decode('utf8', 'replace'))
    data = json.loads(result.stdout)
    streams = data['streams']
    report.update(streams=streams, format=data['format'])
    video = [s for s in streams if s['codec_type'] == 'video']
    audio = [s for s in streams if s['codec_type'] == 'audio']
    expect_audio = report['audio'] != 'silent'
    need(len(video) == 1, 'expected one video stream')
    need(len(audio) == int(expect_audio), 'expected one audio stream' if expect_audio
         else 'silent requires no audio stream')
    need(len(streams) == len(video) + len(audio), 'unexpected extra stream')
    v = video[0]
    need(v['codec_name'] == 'h264' and v['pix_fmt'] == 'yuv420p', 'expected H.264 yuv420p')
    need([v['width'], v['height']] == report['size'], 'resolution mismatch')
    need(not any(d.get('rotation') for d in v.get('side_data_list', [])), 'rotated video')
    need(all(Fraction(v[k]) == report['fps'] for k in ('avg_frame_rate', 'r_frame_rate')),
         'frame rate mismatch')
    need(int(v['nb_frames']) == report['frames'], 'frame count mismatch')
    if audio:
        a = audio[0]
        need(a['codec_name'] == 'aac' and a['channels'] == 2 and int(a['sample_rate']) == 48000,
             'expected stereo AAC at 48 kHz')
    for s in [data['format'], *streams]:
        name = s.get('codec_type', 'container')
        need(abs(float(s['start_time'])) < .001, f'{name}: nonzero start')
        need(abs(float(s['duration']) - report['seconds']) < .001, f'{name}: duration mismatch')


@contextmanager
def _decode(source, output, target):
    cmd = ['ffmpeg', '-v', 'error', '-nostdin', '-xerror', '-err_detect', 'explode',
           '-threads', '4', '-filter_threads', '2', *source, *output, 'pipe:1']
    # Never let a full stderr pipe block an otherwise streaming decode.
    with TemporaryFile(dir=target) as log, sp.Popen(cmd, stdout=sp.PIPE, stderr=log) as proc:
        try:
            yield proc.stdout
            code = proc.wait()
        finally:
            if proc.poll() is None:
                proc.kill()
        log.seek(0)
        message = log.read(3000).decode('utf8', 'replace')
        need(not code and not message, f'ffmpeg ({code}): {message}')


def _samples(cuts, count):
    """Quarter and three-quarter points of each stage, including the film endpoints."""
    need(len(cuts) == 9 and cuts[0] == 0 and cuts[-1] == 1 and
         all(a < b for a, b in zip(cuts, cuts[1:])), 'expected eight increasing stages')
    ids = []
    for a, b in zip(cuts, cuts[1:]):
        # A very short stage can have just one available frame; label it twice.
        first = min(count - 1, math.ceil(a * count))
        last = max(first, math.ceil(b * count) - 1)
        inset = (last - first) // 4
        ids.extend((first + inset, last - inset))
    ids[0], ids[-1] = 0, count - 1
    return ids


def _video(source, master, target, report):
    w, h = report['size']
    count, fps = report['frames'], report['fps']
    ids = report['reviewed_frame_numbers']
    selected = sorted(set(ids))
    # Reject off-grid frames before counting: the second select's n is the
    # index among valid frames. Pass the last frame AND any surplus to EOF.
    tests = [f'eq(n,{i})' for i in selected[:-1]]
    tests.append(f'gte(n,{count - 1})')
    timing = f"select='lte(abs(t*{fps}-n),0.01)'"
    output = ['-map', '0:v:0', '-vf', timing + ",select='" + '+'.join(tests) + "'",
              '-fps_mode', 'passthrough', '-threads:v', '1', '-pix_fmt', 'rgb24', '-f', 'rawvideo']
    thumbs = {}
    last = None
    with _decode(source, output, target) as pipe:
        for i in selected:
            raw = pipe.read(w * h * 3)
            if not raw:
                break
            need(len(raw) == w * h * 3, 'partial RGB frame')
            frame = Image.frombytes('RGB', (w, h), raw)
            del raw
            if i == 0:
                paper = ImageStat.Stat(frame)
                report.update(first_rgb_mean=paper.mean, first_rgb_std=paper.stddev)
            thumbs[i] = np.asarray(frame.resize(size(w, h, 330), Image.Resampling.LANCZOS))
            if i == count - 1:
                last = frame
            del frame
        need(not pipe.read(1), 'extra video frame')
    need(last is not None, 'incomplete video decode or irregular timestamps')
    report['decoded_frames'] = count
    sheet(target / 'contact.jpg', [thumbs[i] for i in ids], [f'{i / fps:.2f}s' for i in ids])
    with Image.open(master) as im:
        ref = im.resize((w, h), Image.Resampling.BICUBIC)
    diff = ImageChops.difference(last, ref)
    report['mae'] = sum(ImageStat.Stat(diff).mean) / 3


def _audio(source, target, report):
    expected = report['seconds'] * 48000
    samples, peak = 0, 0.0
    energy = np.zeros(2, dtype=np.float64)
    with _decode(source, ['-map', '0:a:0', '-f', 'f32le'], target) as pipe:
        while raw := pipe.read(8192 * 8):
            need(len(raw) % 8 == 0, 'partial stereo sample')
            block = np.frombuffer(raw, dtype='<f4').reshape(-1, 2)
            need(np.isfinite(block).all(), 'non-finite PCM')
            # Read through EOF but exclude AAC tail padding from level measurements.
            valid = block[:max(0, expected - samples)]
            samples += len(block)
            if len(valid):
                peak = max(peak, float(np.max(np.abs(valid))))
                energy += np.square(valid, dtype=np.float64).sum(axis=0)
    report.update(decoded_samples=samples, peak=peak)
    need(expected <= samples < expected + 1024, 'decoded audio length mismatch')
    report['rms'] = np.sqrt(energy / expected).tolist()


def verify(movie, master, p, target):
    """Audit a local movie in a fresh target. MAE = -1 means comparison was unavailable."""
    report = dict(ok=False, mae=-1.0, decode='incomplete', file=movie.name, master=master.name)
    try:
        fps, seconds = p.get('fps', 30), p['seconds']
        need(type(fps) is int and fps > 0 and type(seconds) is int and seconds > 0,
             'expected positive integer fps and seconds')
        ids = _samples(p['cuts'], fps * seconds)
        with Image.open(master) as im:
            need(im.format == 'PNG' and im.mode == 'RGB', 'expected an RGB PNG master')
            dimensions = size(*im.size, p['long_edge'])
        report.update(sha256=sha(movie), bytes=movie.stat().st_size, master_sha256=sha(master),
                      seconds=seconds, fps=fps, size=list(dimensions), frames=fps * seconds, audio=p['audio'],
                      cuts_seconds=[t * seconds for t in p['cuts']], reviewed_frame_numbers=ids,
                      reviewed_seconds=[i / fps for i in ids])
        source = ['-protocol_whitelist', 'file', '-f', 'mov', '-i', str(movie)]
        _probe(source, report)
        _video(source, master, target, report)
        if report['audio'] != 'silent':
            _audio(source, target, report)
        report['decode'] = 'complete'
        # Permit warm paper and subtle grain, but not an already painted opening.
        need(min(report['first_rgb_mean']) >= 240 and max(report['first_rgb_std']) < 6,
             'first frame is not blank white paper')
        need(0 <= report['mae'] < 4, 'final RGB MAE must be below 4')
        if report['audio'] != 'silent':
            need(.01 < report['peak'] < 1 and min(report['rms']) > .01,
                 'expected unclipped audio and RMS above 0.01 on both channels')
        report['ok'] = True
    except Exception as exc:
        report['error'] = str(exc) or type(exc).__name__
        raise ValueError(f"{report['error']} (see {target / 'report.json'})") from exc
    finally:
        dump(target / 'report.json', report)
    return report
