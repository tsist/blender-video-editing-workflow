# SPDX-License-Identifier: GPL-3.0-or-later
"""Public CLI create / patch / fresh readback of a trusted native COLOR cut."""
import argparse
import copy
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess
import sys


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main(blender, proof):
    if not sys.platform.startswith('linux'):
        raise SystemExit('This smoke test requires Linux')
    proof.mkdir(mode=0o700, parents=True, exist_ok=False)
    source = proof / 'seed.blend'
    subprocess.run([str(blender), '--background', '--threads', '1', '--factory-startup',
                    '--disable-autoexec', '--offline-mode', '--python-exit-code', '23',
                    '--python-expr', f'import bpy; bpy.ops.wm.save_as_mainfile(filepath={str(source)!r})'],
                   check=True, timeout=60)
    source_sha = digest(source)
    cli = Path(__file__).resolve().parents[1] / 'tools/blenderctl/cli.py'

    def call(label, command, path, sha, args, expected_error=None):
        request = proof / (label + '.request.json')
        request.write_text(json.dumps({'schema_version': '1.0', 'command': command, 'params': {
            'file': str(path), 'expected_sha256': sha, 'resources': [], **args}}), encoding='utf-8')
        run = subprocess.run([sys.executable, '-B', str(cli), '--blender', str(blender),
                              '--jobs-dir', str(proof/'jobs'), 'request', str(request)],
                             capture_output=True, text=True, timeout=90)
        (proof/(label+'.json')).write_text(run.stdout, encoding='utf-8')
        result = json.loads(run.stdout)
        job = Path(result['artifacts']['job_directory'])
        state = json.loads((job/'status.json').read_text())['state']
        if expected_error:
            assert run.returncode and not result['ok'] and state == 'failed', result
            assert result['error']['code'] == expected_error and not (job/'video-candidate.blend').exists()
            return
        assert not run.returncode and result['ok'] and state == 'succeeded', result
        data = result['data']
        assert data['source_unchanged'] and digest(path) == sha
        if command == 'video.run':
            assert data['verification']['status'] == 'passed'
            assert data['checks']['candidate_bytes_unchanged'] == 'passed'
            assert not data['output_files'] and data['recovery']['available'] is False
            assert digest(data['candidate']['file']) == data['candidate']['sha256']
        return data

    a = {'id':'a', 'kind':'COLOR', 'start':1, 'duration':4, 'channel':1,
         'color':[0.2,0.3,0.4,1], 'lock':True}
    b = {**a, 'id':'b', 'start':5, 'lock':False}
    manifest = {'version':'1.0','workflow_id':'native01','scene':'Cut','action':'create',
                'timeline':{'fps':[24,1], 'width':320, 'height':180, 'frame_start':1, 'frame_end_exclusive':9},
                'clips':[a,b]}
    with ThreadPoolExecutor(max_workers=2) as pool:
        creates = [pool.submit(call, label, 'video.run', source, source_sha, {'manifest': manifest})
                   for label in ('create', 'create-peer')]
        first, peer = [task.result()['candidate'] for task in creates]
    assert first['file'] != peer['file']
    patch = {k:manifest[k] for k in ('version','workflow_id','scene')}
    patch.update(action='patch', edits=[{'op':'update','id':'b','changes':{'color':[0.6,0.4,0.2,1]}}])
    second = call('patch','video.run',first['file'],first['sha256'],{'manifest':patch})['candidate']
    rows = call('inspect','video.inspect',second['file'],second['sha256'],
                {'scene':'Cut','workflow_id':'native01'})['inspection']['clips']
    rows = {row['id']:row for row in rows}
    assert set(rows) == {'a','b'} and rows['a']['lock'] and rows['b']['start'] == 5
    assert abs(rows['b']['color'][0] - 0.6) < 1e-6
    locked = copy.deepcopy(patch)
    locked['edits'][0]['id'] = 'a'
    call('locked','video.run',first['file'],first['sha256'],{'manifest':locked},'CONFLICT')
    call('wrong-sha','video.run',source,'0'*64,{'manifest':manifest},'CONFLICT')
    assert digest(source) == source_sha and digest(first['file']) == first['sha256']
    print('PASS: concurrent native creates, patch, cold readback, locked strip, SHA guard and preserved originals')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    main(args.blender.resolve(), args.output.resolve())
