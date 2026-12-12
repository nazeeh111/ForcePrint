"""Recompute the release under .work, without trial data or network access."""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from forceprint import read, require, digest
from transfer_audit import file_hash, source


def verify():
    here = Path.cwd()
    (here/'.work').mkdir(exist_ok=True)
    dst = Path(tempfile.mkdtemp(prefix='replay-',dir=here/'.work'))
    print('Audit directory', dst, flush=True)
    for path in here.glob('*.py'):
        shutil.copy2(path, dst/path.name)
    for name in ('cad','examples','protocol','data','transfer'):
        shutil.copytree(here/name, dst/name,
                        ignore=shutil.ignore_patterns('panel','supplement','__pycache__'))
    (dst/'results').mkdir()

    def run(*args):
        subprocess.run([sys.executable,*args],cwd=dst,check=True)

    def same(path):
        require((here/path).read_bytes()==(dst/path).read_bytes(), f'changed {path}')

    original, commit = source()
    reveal = read('transfer/panel/reveal.json')
    require(reveal['sha256']==commit and
            reveal['outcome_file_sha256']==file_hash('transfer/panel/all.csv'), 'outcome receipt')
    run('-c', 'from study import historical,optimize; historical(); optimize()')
    same('results/replay.csv')
    same('results/design.json')
    run('external_replay.py')
    same('transfer/nylon-replay.csv')
    run('search.py')
    for tag in ('base', 'expanded'):
        for suffix in ('-design.json','-pairs.json','-ambiguity.csv'):
            same('transfer/'+tag+suffix)
    run('sensitivity.py')
    run('request_map.py')
    for name in ('displacement.csv','sensitivity.csv','blindspot.json','impossibility.json',
                 'histories.json','request-map.csv'):
        same('transfer/'+name)
    run('challenge.py','seal','transfer/panel')
    run('challenge.py','score','transfer/panel')
    for name in ('all.csv','summary.csv','contrasts.csv'):
        same('transfer/panel/'+name)
    fresh = read(dst/'transfer/panel/forecasts.json')
    fresh['time'] = original['time']
    require(digest(fresh)==commit, 'changed forecasts')
    # Bind supplemental predictions to the actual archival timestamp and receipt.
    for name in ('forecasts.json','receipt.json'):
        path = Path('transfer/panel')/name
        shutil.copy2(here/path,dst/path)
    run('transfer_audit.py','seal','transfer/supplement')
    same('transfer/supplement/fresh.lock.json')
    run('transfer_audit.py','score','transfer/supplement')
    for name in ('trials.csv','summary.csv'):
        same('transfer/supplement/'+name)
    run('-m','unittest','-v')
    print('All searches, historical replays, forecasts and scores reproduced.')


if __name__ == '__main__':
    verify()
