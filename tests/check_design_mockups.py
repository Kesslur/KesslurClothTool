from playwright.sync_api import sync_playwright
from pathlib import Path
with sync_playwright() as p:
 b=p.chromium.launch(headless=True);page=b.new_page(viewport={'width':1100,'height':900});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.goto(Path('tests/artifacts/kesslur-designs-preview.html').resolve().as_uri());page.wait_for_timeout(2500)
 print('Frames:',[(f.url[:80])for f in page.frames],flush=True)
 f=page.frames[1];f.locator('.kc-window').first.wait_for();print('Windows:',f.locator('.kc-window').count(),flush=True)
 for i,name in enumerate(['ember','midnight','porcelain','violet']):
  f.evaluate('(i)=>document.querySelectorAll("[data-variant]").forEach((s,j)=>s.hidden=i!==j)',i)
  section=f.locator('[data-variant]').nth(i);win=section.locator('.kc-window');assert win.is_visible()
  assert f.evaluate('document.documentElement.scrollWidth<=document.documentElement.clientWidth+1')
  assert win.locator('.kc-scene>img').evaluate('(i)=>i.complete&&i.naturalWidth>0')
  win.locator('input[type=search]').fill('cotton');assert win.locator('.kc-garment:not([hidden])').count()==1
  win.locator('input[type=search]').fill('');win.locator('.kc-gta').click();assert all(x=='Imported'for x in win.locator('.kc-garment:not([hidden])').evaluate_all('(rows)=>rows.map(r=>r.dataset.source)'));win.locator('.kc-gta').click()
  page.screenshot(path='tests/artifacts/kesslur-'+name+'.png',full_page=True)
 page.set_viewport_size({'width':360,'height':1400});page.wait_for_timeout(100)
 for i in range(4):
  f.evaluate('(i)=>document.querySelectorAll("[data-variant]").forEach((s,j)=>s.hidden=i!==j)',i);assert f.evaluate('document.documentElement.scrollWidth<=document.documentElement.clientWidth+1')
 page.screenshot(path='tests/artifacts/kesslur-mobile.png',full_page=True);assert not errors,errors;b.close();print('PASS four themes, search, source toggle, loaded images and responsive widths',flush=True)
