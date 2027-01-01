"""Headless actual WebView2 -> D3D11 scene integration, isolated workspace."""
import sys,pathlib,tempfile,threading,subprocess,json,time,os
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server
ROOT=pathlib.Path(__file__).resolve().parents[1];ART=ROOT/'tests/artifacts';report=ART/'directx-desktop.json'
with tempfile.TemporaryDirectory(dir=ROOT/'build',ignore_cleanup_errors=True)as tmp:
 server.DATA=pathlib.Path(tmp);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir()
 http=server.LocalServer(('127.0.0.1',0),server.Handler);threading.Thread(target=http.serve_forever,daemon=True).start()
 try:
  report.unlink(missing_ok=True)
  process=subprocess.Popen([*([str(ROOT/'dist/Clothroom-v0.7/_internal/tools/desktop/bin/KesslurClothTool.Desktop.exe')]if '--packaged'in sys.argv else[str(ROOT/'tools/desktop/publish/KesslurClothTool.Desktop.exe')]if '--published'in sys.argv else[str(ROOT/'build/dotnet-sdk/dotnet.exe'),str(ROOT/'tools/desktop/bin/Debug/net8.0-windows/KesslurClothTool.Desktop.dll')]),'http://127.0.0.1:'+str(http.server_port),'--headless-test',str(report),'--profile',str(server.DATA/'browser'),'--assets',str(server.ASSETS),'--warp'],creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
  try:code=process.wait(timeout=180)
  except subprocess.TimeoutExpired:
   process.kill();process.wait();raise AssertionError('Native desktop timed out; '+pathlib.Path(str(report)+'.state.json').read_text())
  assert report.exists(),pathlib.Path(str(report)+'.state.json').read_text()if pathlib.Path(str(report)+'.state.json').exists()else pathlib.Path(tempfile.gettempdir(),'KesslurClothTool-desktop-error.txt').read_text()
  data=json.loads(report.read_text());assert data['meshes']>20 and data['geometry']>10 and data['textures']>5,data
  print('PASS native desktop room, rigged character, local texture resources',data,flush=True)
 finally:http.shutdown();http.server_close()
