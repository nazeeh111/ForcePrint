"""Custodian schedule. Never send the key to a technician."""
import secrets,sys
from pathlib import Path
from engine import SLOTS
from study import csvout
from challenge import write, now
from forceprint import read
from field import sha,PLAN
from itertools import product

PRINTERS=('East1','East2','West1','West2')
def generate(dest):
    dest=Path(dest)
    dest.mkdir(parents=True,exist_ok=False)
    rng=secrets.SystemRandom()
    key=[]
    jobs=[]
    for machine in PRINTERS:
        blocks=list(product(('lot1','lot2'),'ABC'))
        rng.shuffle(blocks)
        for order,(lot,request) in enumerate(blocks,1):
            arms=list(SLOTS)
            rng.shuffle(arms)
            block=secrets.token_hex(8)
            for i,arm in enumerate(arms,1):
                record=dict(id=secrets.token_hex(10),printer=machine,lot=machine+'-'+lot,
                            block=block,block_order=order,target_order=i)
                jobs.append(record)
                key.append(dict(**record,request=request,method=arm,status='pending'))
    csvout(dest/'private.csv',key)
    csvout(dest/'tickets.csv',jobs)
    for name,request in read('protocol/requests.json').items():
        write(dest/(name+'.json'),request)
    write(dest/'cohort.template.json',dict(source='physical',excluded_Lbt_mm=[],
          excluded_printers=[],excluded_lots=[],
          printers={p:dict(shop='',printer_serial='',profile_sha256='') for p in PRINTERS},
          lots={row['lot']:'' for row in key}))
    write(dest/'receipts.template.json',{row['id']:None for row in key})
    write(dest/'commit.json',dict(created=now(),thresholds=PLAN,
          hashes={f:sha(dest/f) for f in ('private.csv','tickets.csv')},
          requests=sha('protocol/requests.json'),script=sha(__file__)))
    print('commit.json SHA-256',sha(dest/'commit.json'))
if __name__=='__main__':generate(sys.argv[1])
