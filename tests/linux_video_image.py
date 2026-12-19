# SPDX-License-Identifier: GPL-3.0-or-later
"""Native Linux replay: real movie -> verified PNG -> managed IMAGE cut."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def descriptor(path):
    return {'file': str(path), 'expected_sha256': digest(path)}


def dump(path, value):
    path.write_text(json.dumps(value), encoding='utf-8')
    return path


def main(blender, proof, ffmpeg, ffprobe):
    if sys.platform != 'linux':
        raise SystemExit('Linux required')
    proof.mkdir(mode=0o700, parents=True, exist_ok=False)
    tools = [Path(shutil.copy2(tool, proof / name)) for name, tool in
             (('ffmpeg', ffmpeg), ('ffprobe', ffprobe))]
    descriptors = [dump(proof / (tool.name + '.json'), descriptor(tool)) for tool in tools]
    movie = proof / 'synthetic.mp4'
    subprocess.run([str(tools[0]), '-v', 'error', '-nostdin', '-n', '-f', 'lavfi', '-i',
                    'testsrc=size=64x48:rate=24:duration=0.5', '-an', '-c:v', 'libx264', '-crf', '0',
                    '-threads', '1', '-pix_fmt', 'yuv420p', str(movie)], check=True, timeout=30)
    movie_sha = digest(movie)
    spec = dump(proof/'media-source.json', {'clip_id': 'shot', 'source': descriptor(movie),
                'fps': [24, 1], 'color_policy': 'SDR_SRGB_ASSERT', 'audio': 'NONE'})
    helper = ROOT/'skills/blender-video-editing/scripts/prepare_media.py'
    options = ['--ffmpeg', str(descriptors[0]), '--ffprobe', str(descriptors[1]), '--max-frames', '24']
    derived = proof/'conformed'
    subprocess.run([sys.executable, '-B', str(helper), '--source-manifest', str(spec),
                    '--output-dir', str(derived), *options], check=True, timeout=45)
    received = json.loads((derived/'media-manifest.json').read_text(encoding='utf-8'))
    assert received['status'] == 'passed' and received['frame_count'] == 12
    assert received['input_frame_count'] == 12
    assert [r['source_index'] for r in received['mapping']] == list(range(12))
    resources = received['timeline_resources']
    assert len(resources) == len({row['expected_sha256'] for row in resources}) == 12
    assert not any(row['file'].endswith('.mp4') for row in resources)

    wrong = dump(proof/'bad-media.json', {**json.loads(spec.read_text()),
                                        'source': {'file': str(movie), 'expected_sha256': '0'*64}})
    bad_dir = proof/'reject-conform'
    bad = subprocess.run([sys.executable, '-B', str(helper), '--source-manifest', str(wrong),
                          '--output-dir', str(bad_dir), *options], capture_output=True, text=True, timeout=30)
    assert bad.returncode and 'SHA mismatch' in bad.stderr and not bad_dir.exists()
    proof_playlist = proof/'playlist.mp4'
    proof_playlist.write_text('ffconcat version 1.0\nfile synthetic.mp4\n')
    playlist_request = dump(proof/'playlist.json', {**json.loads(spec.read_text()),
                                                   'source': descriptor(proof_playlist)})
    playlist_out = proof/'reject-playlist'
    rejected = subprocess.run([sys.executable, '-B', str(helper), '--source-manifest', str(playlist_request),
                               '--output-dir', str(playlist_out), *options],
                              capture_output=True, text=True, timeout=30)
    assert rejected.returncode and not (playlist_out/'image').exists()

    source = proof/'seed.blend'
    subprocess.run([str(blender), '--background', '--threads', '1', '--factory-startup',
                    '--disable-autoexec', '--offline-mode', '--python-exit-code', '23',
                    '--python-expr', f'import bpy; bpy.ops.wm.save_as_mainfile(filepath={str(source)!r})'],
                   check=True, timeout=40)
    source_sha = digest(source)
    cli = ROOT/'tools/blenderctl/cli.py'

    def call(label, command, path, sha, args, error=None, media=None):
        request = dump(proof/(label+'.request.json'), {'schema_version': '1.0', 'command': command,
            'params': {'file': str(path), 'expected_sha256': sha,
                       'resources': resources if media is None else media, **args}})
        process = subprocess.run([sys.executable, '-B', str(cli), '--blender', str(blender),
                                  '--jobs-dir', str(proof/'jobs'), 'request', str(request)],
                                 capture_output=True, text=True, timeout=100)
        (proof/(label+'.json')).write_text(process.stdout)
        result = json.loads(process.stdout)
        job_path = result['artifacts'].get('job_directory')
        if error:
            assert process.returncode and not result['ok'] and result['error']['code'] == error, result
            if job_path:
                job = Path(job_path)
                assert json.loads((job/'status.json').read_text())['state'] == 'failed', result
                assert not (job/'video-candidate.blend').exists(), result
            return
        state = json.loads((Path(job_path)/'status.json').read_text())['state']
        assert not process.returncode and result['ok'] and state == 'succeeded', result
        data = result['data']
        if command == 'video.run':
            assert data['verification']['status'] == 'passed'
            assert digest(data['candidate']['file']) == data['candidate']['sha256']
        assert data['source_unchanged'] and digest(path) == sha
        return data

    clip = {**received['clip_templates'][0], 'start': 3, 'duration': 10}
    bg = {'id': 'background', 'kind': 'COLOR', 'start': 1, 'duration': 12,
          'channel': 2, 'color': [0.2, 0.3, 0.4, 1], 'lock': True}
    manifest = {'version': '1.0', 'workflow_id': 'png01', 'scene': 'Cut', 'action': 'create',
                'timeline': {'fps': [24, 1], 'width': 64, 'height': 48,
                             'frame_start': 1, 'frame_end_exclusive': 13}, 'clips': [clip, bg]}
    first = call('create', 'video.run', source, source_sha, {'manifest': manifest})['candidate']
    patch = {key: manifest[key] for key in ('version', 'workflow_id', 'scene')}
    patch.update(action='patch', edits=[{'op': 'update', 'id': 'shot', 'changes': {'duration': 7}}])
    second = call('trim', 'video.run', first['file'], first['sha256'], {'manifest': patch})['candidate']
    info = {'scene': 'Cut', 'workflow_id': 'png01'}
    after = call('cold', 'video.inspect', second['file'], second['sha256'], info)
    rows = {row['id']: row for row in after['inspection']['clips']}
    assert (rows['shot']['kind'], rows['shot']['start'], rows['shot']['duration']) == ('IMAGE', 3, 7), rows
    assert rows['background']['lock'] and rows['background']['duration'] == 12
    assert after['resource_paths'] == sorted(row['file'] for row in resources)
    call('missing-declaration', 'video.run', source, source_sha, {'manifest': manifest}, 'INVALID_REQUEST', resources[:-1])
    bad = copy.deepcopy(resources)
    bad[-1]['expected_sha256'] = 'a'*64
    call('wrong-declaration', 'video.inspect', second['file'], second['sha256'], info, 'CONFLICT', bad)
    call('reject-external-movie', 'video.inspect', second['file'], second['sha256'], info,
         'UNSUPPORTED', [descriptor(movie), *resources])
    impostor = proof/'not-a-frame.png'
    impostor.write_text('This is not a PNG', encoding='utf-8')
    invalid = copy.deepcopy(manifest)
    invalid['clips'][0]['source']['files'][0] = descriptor(impostor)
    call('reject-invalid-image', 'video.run', source, source_sha, {'manifest': invalid},
         'VALIDATION_FAILED', [descriptor(impostor), *resources[1:]])
    assert digest(movie) == movie_sha and all(digest(row['file']) == row['expected_sha256'] for row in resources)
    print('PASS: 12 decoded frames, guarded IMAGE create and 10-to-7 trim, cold readback and refusal cases')


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    for name in ('blender', 'ffmpeg', 'ffprobe', 'output'):
        p.add_argument('--' + name, type=Path, required=True)
    a = p.parse_args()
    main(a.blender.resolve(), a.output.resolve(), a.ffmpeg.resolve(), a.ffprobe.resolve())
