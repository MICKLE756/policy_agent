#!/usr/bin/env python3
"""Build the v1.2 candidate database without demonstration tickets. Not approval."""
import json,sqlite3
from pathlib import Path
import library_cli as l, library_pipeline as p
from run_pipeline_demo import DB,OUT,SRC,copydb

def main():
    dest=DB.with_name('library_v12_candidate.sqlite')
    copydb(DB,dest)
    c=p.init(l.connect(dest)); before=l.status(c)
    for row in c.execute("SELECT id FROM records WHERE asset_id='OPEN-SAMPLE' AND kind IN ('product_table_row','voc_coded') ORDER BY id").fetchall():
        p.process(c,row[0])
    fda=p.intake(c,l.read(SRC/'fda_manifest.json'),SRC)
    for rid in fda['record_ids']:p.process(c,rid)
    after=l.status(c)
    assert after['counts']['assertions']-before['counts']['assertions']==76
    assert after['counts']['measures']==before['counts']['measures']
    assert after['approval_counts'].get('approved',0)==0
    assert after['integrity']=='ok' and after['foreign_key_issues']==0
    assert c.execute('SELECT COUNT(*) FROM svc_tickets').fetchone()[0]==0
    c.close()
    receipt={'state':'candidate_snapshot_built_not_approved','database':str(dest.relative_to(l.ROOT)),'baseline':str(DB.relative_to(l.ROOT)),'baseline_preserved':True,'sha256':l.h(dest.read_bytes()),'before':before,'after':after,'new_assertions':76,'demo_tickets':0}
    l.put(OUT/'candidate_snapshot_receipt.json',receipt)
    print(json.dumps({'state':receipt['state'],'assertions':after['counts']['assertions'],'new':76,'measures':after['counts']['measures'],'integrity':after['integrity']},ensure_ascii=False))
if __name__=='__main__':main()
