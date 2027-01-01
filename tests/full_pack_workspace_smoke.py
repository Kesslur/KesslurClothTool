"""Verify the actual executable opens and previews the full isolated pack."""
from pathlib import Path
import json,os,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1];WORKSPACE=ROOT/'workspace/77eup-processing';runtime=json.loads((WORKSPACE/'runtime.json').read_text());url=runtime['url'].split('/?')[0]
with sync_playwright()as p:
 browser=p.chromium.launch(executable_path=os.environ['KCT_TEST_BROWSER'],headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=browser.new_page(viewport={'width':1920,'height':1080});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.goto(url+'/?project=77eup-processed');wait(page,"window.clothroom&&document.documentElement.dataset.workspaceRestored==='true'",240)
 assert page.evaluate('clothroom.project.items.length')==4033
 assert page.locator('.version').inner_text()=='v0.12.5 · LOCAL'
 assert page.evaluate("clothroom.project.items.every(i=>i.gender&&i.component&&i.nativeSource)")
 samples=[]
 for tail in ['^hair_061_u.ydd','^hand_062_u.ydd','^p_head_074.ydd']:
  item=page.evaluate("tail=>clothroom.project.items.find(i=>i.sourceName.endsWith(tail)&&i.sourceName.startsWith(tail.startsWith('^p_')?'mp_m_':'mp_f_'))",tail);assert item,tail;page.locator('#search').fill(item['name']);page.locator('[data-item="'+item['id']+'"] .item-copy').click();wait(page,"document.getElementById('loading-overlay').hidden",180);assert page.evaluate("id=>clothroom.room.items.has(id)",item['id']);samples.append(item['sourceName'])
 assert not errors,errors;page.screenshot(path=str(ART/'77eup-full-workspace.png'));result={'items':4033,'samples':samples,'jsErrors':errors,'isolatedWorkspace':str(WORKSPACE)};(ART/'77eup-full-workspace.json').write_text(json.dumps(result,indent=2));print('PASS isolated full-pack executable workspace:',json.dumps(result),flush=True);browser.close()
