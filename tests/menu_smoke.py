"""Headless menu wiring; FiveM natives are deliberately mocked here."""
import pathlib,sys,threading
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server
from playwright.sync_api import sync_playwright

def run():
 http=server.LocalServer(('127.0.0.1',0),server.Handler);threading.Thread(target=http.serve_forever,daemon=True).start();url='http://127.0.0.1:'+str(http.server_port)
 try:
  with sync_playwright()as p:
   browser=p.chromium.launch(headless=True);page=browser.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   page.add_init_script("""window.GetParentResourceName=()=> 'clothroom_inspector';window.calls=[];window.fetch=async(url,options)=>{const name=url.split('/').pop(),data=JSON.parse(options.body);calls.push({name,data});return{json:async()=>name==='variations'?{drawables:5,textures:3,drawable:data.drawable}:name==='health'?{checked:2,missing:[]}:{ok:true}}};""")
   page.goto(url+'/fivem/clothroom_inspector/html/index.html');page.evaluate("""()=>window.postMessage({action:'open',state:{gender:'male',collections:[{name:'test',label:'Test'}],catalog:[{id:'hat',name:'Hat',gender:'male',prop:true,component:0,drawable:1,collection:'test',metadata:{variantItems:['hat2']}},{id:'hat2',name:'Other hat',gender:'male',prop:true,component:0,drawable:2,collection:'test'}],outfits:[{name:'Uniform',gender:'male',items:[]}],tattoos:[{name:'Badge',gender:'male'}]}},'*')""");page.locator('body.open').wait_for();page.locator('#catalog').select_option('0');page.wait_for_timeout(100);assert page.evaluate("calls.some(c=>c.name==='wear'&&c.data.prop&&c.data.slot===0)")
   page.locator('#variants').select_option('1');page.wait_for_timeout(100);assert page.locator('#style-number').inner_text()=='3';page.locator('#outfits').select_option('1');page.locator('#tattoos').select_option('1');page.locator('#pack-health').click();page.wait_for_timeout(150);assert page.evaluate("['outfit','tattoo','health'].every(name=>calls.some(c=>c.name===name))");assert '2 garments checked'in page.locator('#status').inner_text();assert not errors,errors;browser.close();print('PASS props, alternative versions, outfit/tattoo callbacks and loaded-pack report',flush=True)
 finally:http.shutdown();http.server_close()

if __name__=='__main__':run()
