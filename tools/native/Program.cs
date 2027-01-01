using CodeWalker.GameFiles;
using CodeWalker.Utils;
using System.Text.Json;
using System.Globalization;
using System.Text.RegularExpressions;
CultureInfo.CurrentCulture=CultureInfo.InvariantCulture;
CultureInfo.CurrentUICulture=CultureInfo.InvariantCulture;
void SafeTextures(IEnumerable<Texture> textures){foreach(var texture in textures??Array.Empty<Texture>()){var name=texture.Name;if(string.IsNullOrEmpty(name)||name is "."or".."||name.Length>180||name.IndexOfAny(Path.GetInvalidFileNameChars())>=0)throw new Exception("Unsafe embedded texture name in native asset");}}
void SafeDrawables(IEnumerable<Drawable> drawables){foreach(var drawable in drawables??Array.Empty<Drawable>())SafeTextures(drawable.ShaderGroup?.TextureDictionary?.Textures?.data_items);}
void Walk(RpfFile f,List<RpfFileEntry> entries){if(f.AllEntries!=null)entries.AddRange(f.AllEntries.OfType<RpfFileEntry>());if(f.Children!=null)foreach(var c in f.Children)Walk(c,entries);}
string RoomTextureXml(string folder,Func<string,string> emit){
 var stage=Path.Combine(folder,".textures-"+Guid.NewGuid().ToString("N"));Directory.CreateDirectory(stage);
 long Area(string file){if(!File.Exists(file))return 0;using var stream=File.OpenRead(file);using var reader=new BinaryReader(stream);stream.Position=12;return(long)reader.ReadInt32()*reader.ReadInt32();}
 try{var xml=emit(stage);foreach(var path in Directory.GetFiles(stage,"*.dds")){var target=Path.Combine(folder,Path.GetFileName(path));if(Area(path)>=Area(target))File.Copy(path,target,true);}return xml;}
 finally{foreach(var path in Directory.GetFiles(stage))File.Delete(path);Directory.Delete(stage);}
}
if(args.Length>0&&args[0]=="worker"){DecodeWorker.Run();return;}
if(args.Length<3)throw new Exception("Usage: Native list|peds game-folder output-folder");
var command=args[0];var input=Path.GetFullPath(args[1]);var output=Path.GetFullPath(args[2]);Directory.CreateDirectory(output);
if(command.StartsWith("animation-")){AnimationTools.Run(command,input,output);return;}
if(command=="audit-texture-probe"){BulkAudit.Probe(input,output);return;}
if(command=="audit-import-models"){ImportModelAudit.Run(input,output);return;}
if(command=="audit-batch"){BulkAudit.Run(input,output);return;}
if(command=="texture-info"){DecodeWorker.TextureInfo(input,output);return;}
if(command.StartsWith("stock-"))StockTools.Run(command,input,output);
if(command is "convert-enhanced" or "convert-legacy"){
 var bytes=File.ReadAllBytes(input);var version=BitConverter.ToUInt32(bytes,4);var ext=Path.GetExtension(input).ToLowerInvariant();var enhanced=command=="convert-enhanced";
 RpfManager.IsGen9=ext==".ydd"?version==159:ext==".yft"?version==171:ext==".ytd"&&version==5;
 byte[] converted;
 if(ext==".ydd"){var file=new YddFile();file.Load(bytes);var stage=Path.Combine(output,"conversion-"+Guid.NewGuid().ToString("N"));Directory.CreateDirectory(stage);var xml=SafeTextureXml.Ydd(file,stage);RpfManager.IsGen9=false;file=XmlYdd.GetYdd(xml,stage);RpfManager.IsGen9=enhanced;converted=file.Save();var check=new YddFile();check.Load(converted);if(check.Drawables.Length!=file.DrawableDict.Drawables.data_items.Length)throw new Exception("Edition conversion lost a drawable");}
 else if(ext==".ytd"){var file=new YtdFile();file.Load(bytes);var stage=Path.Combine(output,"conversion-"+Guid.NewGuid().ToString("N"));Directory.CreateDirectory(stage);var xml=SafeTextureXml.Ytd(file,stage);RpfManager.IsGen9=false;file=XmlYtd.GetYtd(xml,stage);RpfManager.IsGen9=enhanced;converted=file.Save();var check=new YtdFile();check.Load(converted);if(check.TextureDict.Textures.data_items.Length!=file.TextureDict.Textures.data_items.Length)throw new Exception("Edition conversion lost a texture");}
 else if(ext==".yft"){var file=new YftFile();file.Load(bytes);var stage=Path.Combine(output,"conversion-"+Guid.NewGuid().ToString("N"));Directory.CreateDirectory(stage);var xml=SafeTextureXml.Yft(file,stage);RpfManager.IsGen9=false;file=XmlYft.GetYft(xml,stage);RpfManager.IsGen9=enhanced;converted=file.Save();var check=new YftFile();check.Load(converted);if(check.Fragment==null)throw new Exception("Converted ped fragment is empty");}
 else throw new Exception("Edition conversion supports YDD, YTD and YFT");
 File.WriteAllBytes(Path.Combine(output,Path.GetFileName(input)),converted);Console.WriteLine("Converted and reloaded "+Path.GetFileName(input));
}
if(command=="shader-textures"){
 var request=JsonDocument.Parse(File.ReadAllText(input)).RootElement;var game=request.GetProperty("game").GetString();var names=request.GetProperty("names").EnumerateArray().Select(n=>n.GetString()).Where(n=>!string.IsNullOrWhiteSpace(n)).ToHashSet(StringComparer.OrdinalIgnoreCase);if(names.Count>128)throw new Exception("Too many shared texture names");GTA5Keys.LoadFromPath(game);var found=new List<string>();
 foreach(var archive in new[]{"common.rpf","update/update.rpf"}.Concat(Enumerable.Range(0,23).Select(i=>"x64"+(char)(97+i)+".rpf"))){string path=Path.Combine(game,archive);if(!File.Exists(path))continue;var rpf=new RpfFile(path,archive);rpf.ScanStructure(null,e=>Console.Error.WriteLine(e));var entries=new List<RpfFileEntry>();Walk(rpf,entries);var related=entries.Where(e=>e.Name.StartsWith("v_ret_ps_")&&e.Name.EndsWith(".ydr")).Select(e=>Path.GetDirectoryName(e.Path)).ToHashSet(StringComparer.OrdinalIgnoreCase);foreach(var entry in entries.Where(e=>e.Name.EndsWith(".ytd")&&(related.Contains(Path.GetDirectoryName(e.Path))||e.Name.Contains("v_ret_ps")||e.Path.Contains("textures")||new[]{"graphics.ytd","ped_shared.ytd","pedshare.ytd","shared.ytd","v_ret_ps.ytd","v_int_44.ytd"}.Contains(e.Name)))){try{var dictionary=new YtdFile();dictionary.Load(entry.File.ExtractFile(entry),entry);foreach(var texture in dictionary.TextureDict?.Textures?.data_items??Array.Empty<Texture>())if(names.Contains(texture.Name)){SafeTextures(new[]{texture});File.WriteAllBytes(Path.Combine(output,texture.Name+".dds"),SafeTextureXml.Dds(texture));found.Add(texture.Name);names.Remove(texture.Name);}}catch(Exception error){Console.Error.WriteLine(entry.Name+": "+error.Message);}if(names.Count==0)break;}if(names.Count==0)break;}
 File.WriteAllText(Path.Combine(output,"shared-textures.json"),JsonSerializer.Serialize(new{found,missing=names.ToArray()}));Console.WriteLine("Resolved "+found.Count+" shared textures");return;
}
if(command=="room"){
 GTA5Keys.LoadFromPath(input);var home=new RpfFile(Path.Combine(input,"x64h.rpf"),"x64h.rpf");home.ScanStructure(null,e=>Console.Error.WriteLine(e));var local=new List<RpfFileEntry>();Walk(home,local);
 var type=local.First(e=>e.Name=="v_int_44.ytyp");var ytyp=new YtypFile();ytyp.Load(type.File.ExtractFile(type),type);var xml=MetaXml.GetXml(ytyp,out var filename);File.WriteAllText(Path.Combine(output,"v_int_44.ytyp.xml"),xml);
 var doc=System.Xml.Linq.XDocument.Parse(xml);var mlo=doc.Descendants("Item").First(e=>(string)e.Attribute("type")=="CMloArchetypeDef"&&e.Element("rooms").Elements("Item").Any(r=>(string)r.Element("name")=="V_Michael_1_M_Ward"));
 var room=mlo.Element("rooms").Elements("Item").First(r=>(string)r.Element("name")=="V_Michael_1_M_Ward");var indices=((string)room.Element("attachedObjects")).Split((char[])null,StringSplitOptions.RemoveEmptyEntries).Select(int.Parse);var entities=mlo.Element("entities").Elements("Item").ToArray();var shellHashes=new[]{"v_44_shell","v_44_shell_dt","v_44_shell2"}.Select(n=>"hash_"+JenkHash.GenHash(n).ToString("X8")).ToHashSet();indices=indices.Concat(Enumerable.Range(0,entities.Length).Where(i=>shellHashes.Contains((string)entities[i].Element("archetypeName"))));
 var hashes=indices.Select(i=>(string)entities[i].Element("archetypeName")).ToHashSet(StringComparer.OrdinalIgnoreCase);var roomIndex=mlo.Element("rooms").Elements("Item").ToList().IndexOf(room);var defaultSet=mlo.Element("entitySets").Elements("Item").First(e=>(string)e.Element("name")=="v_michael_m_items");var setLocations=((string)defaultSet.Element("locations")).Split((char[])null,StringSplitOptions.RemoveEmptyEntries).Select(int.Parse).ToArray();hashes.UnionWith(defaultSet.Element("entities").Elements("Item").Where((e,i)=>setLocations[i]==roomIndex).Select(e=>(string)e.Element("archetypeName")));var matched=new List<RpfFileEntry>();
 foreach(var archive in Enumerable.Range(0,23).Select(i=>"x64"+(char)(97+i)+".rpf")){
 var entries=local;if(archive!="x64h.rpf"){var rpf=new RpfFile(Path.Combine(input,archive),archive);rpf.ScanStructure(null,e=>Console.Error.WriteLine(e));entries=new List<RpfFileEntry>();Walk(rpf,entries);}
 foreach(var e in entries.Where(e=>e.Name.EndsWith(".ydr")&&hashes.Contains("hash_"+JenkHash.GenHash(Path.GetFileNameWithoutExtension(e.Name)).ToString("X8")))){matched.Add(e);var f=new YdrFile();f.Load(e.File.ExtractFile(e),e);SafeDrawables(new[]{f.Drawable});File.WriteAllText(Path.Combine(output,e.Name+".xml"),RoomTextureXml(output,stage=>SafeTextureXml.Ydr(f,stage)));}
 foreach(var e in entries.Where(e=>e.Name.EndsWith(".ytd")&&(e.Path.Contains("v_int_44.rpf")||hashes.Contains("hash_"+JenkHash.GenHash(Path.GetFileNameWithoutExtension(e.Name)).ToString("X8"))))){var f=new YtdFile();f.Load(e.File.ExtractFile(e),e);SafeTextures(f.TextureDict?.Textures?.data_items);File.WriteAllText(Path.Combine(output,e.Name+".xml"),RoomTextureXml(output,stage=>SafeTextureXml.Ytd(f,stage)));}
 }
 File.WriteAllText(Path.Combine(output,"room-catalog.json"),JsonSerializer.Serialize(matched.Select(e=>new{e.Name,e.Path}),new JsonSerializerOptions{WriteIndented=true}));Console.WriteLine("Extracted "+matched.Count+" wardrobe models");
}
if(command=="body-catalog"||command=="body-part"){
 var game=input;JsonElement request=default;
 if(command=="body-part"){request=JsonDocument.Parse(File.ReadAllText(input)).RootElement;game=request.GetProperty("game").GetString();}
 GTA5Keys.LoadFromPath(game);var rpf=new RpfFile(Path.Combine(game,"x64v.rpf"),"x64v.rpf");rpf.ScanStructure(null,e=>Console.Error.WriteLine(e));var entries=new List<RpfFileEntry>();Walk(rpf,entries);
 var catalog=entries.Where(e=>e.Path.Contains("\\mp_m_freemode_01\\")||e.Path.Contains("\\mp_f_freemode_01\\")).Where(e=>Regex.IsMatch(e.Name,@"^(head|uppr|lowr|feet|hair)_\d{3}_[ur]\.ydd$" )).Select(e=>new{e.Name,e.Path,gender=e.Path.Contains("mp_f_freemode_01")?"female":"male"}).ToArray();
 if(command=="body-catalog")File.WriteAllText(Path.Combine(output,"body-catalog.json"),JsonSerializer.Serialize(catalog));
 else{
 var gender=request.GetProperty("gender").GetString();var component=request.GetProperty("component").GetString();var index=request.GetProperty("drawable").GetInt32();
 if(!new[]{"male","female"}.Contains(gender)||!new[]{"head","uppr","lowr","feet","hair"}.Contains(component)||index<0||index>999)throw new Exception("Invalid body component");
 var ped="mp_"+(gender=="female"?"f":"m")+"_freemode_01";var prefix=component+"_"+index.ToString("D3");var model=catalog.First(e=>e.gender==gender&&e.Name.StartsWith(prefix+"_"));
 foreach(var entry in entries.Where(e=>e.Path==model.Path||e.Path.Contains("\\"+ped+"\\")&&e.Name.StartsWith(component+"_diff_"+index.ToString("D3")+"_")&&e.Name.EndsWith(".ytd"))){var bytes=entry.File.ExtractFile(entry);if(entry.Name.EndsWith(".ydd")){var f=new YddFile();f.Load(bytes,entry);SafeDrawables(f.Drawables);File.WriteAllBytes(Path.Combine(output,entry.Name),f.Save());File.WriteAllText(Path.Combine(output,entry.Name+".xml"),SafeTextureXml.Ydd(f,output));}else{var f=new YtdFile();f.Load(bytes,entry);SafeTextures(f.TextureDict?.Textures?.data_items);File.WriteAllText(Path.Combine(output,entry.Name+".xml"),SafeTextureXml.Ytd(f,output));}}
 }
}
if(command is "list" or "peds" or "peds-m" or "peds-f"){
 GTA5Keys.LoadFromPath(input);var rpf=new RpfFile(Path.Combine(input,"x64v.rpf"),"x64v.rpf");rpf.ScanStructure(null,e=>Console.Error.WriteLine(e));var entries=new List<RpfFileEntry>();Walk(rpf,entries);
 var candidates=entries.Where(e=>e.Path.Contains("mp_m_freemode_01")||e.Path.Contains("mp_f_freemode_01")).Select(e=>new{e.Name,e.Path}).ToArray();File.WriteAllText(Path.Combine(output,"catalog.json"),JsonSerializer.Serialize(candidates,new JsonSerializerOptions{WriteIndented=true}));Console.WriteLine("Found "+candidates.Length+" freemode entries");
 if(command!="list")foreach(var sex in command=="peds"?new[]{"m","f"}:new[]{command[^1..]}){
  var ped="mp_"+sex+"_freemode_01";var folder=Path.Combine(output,sex=="m"?"male":"female");Directory.CreateDirectory(folder);
  var selected=entries.Where(e=>e.Name==ped+".yft"||(e.Path.Contains("\\"+ped+"\\")&&Regex.IsMatch(e.Name,@"^(head|uppr|lowr|feet|hand|hair|jbib|teef|eyes)_(diff_)?000.*\.(ydd|ytd)$"))).ToArray();
  foreach(var entry in selected){var data=entry.File.ExtractFile(entry);if(data==null)throw new Exception("Could not read "+entry.Name);File.WriteAllBytes(Path.Combine(folder,entry.Name),data);if(entry.Name.EndsWith(".yft")){var f=new YftFile();f.Load(data,entry);File.WriteAllBytes(Path.Combine(folder,entry.Name),f.Save());File.WriteAllText(Path.Combine(folder,entry.Name+".xml"),SafeTextureXml.Yft(f,folder));}if(entry.Name.EndsWith(".ydd")){var f=new YddFile();f.Load(data,entry);File.WriteAllBytes(Path.Combine(folder,entry.Name),f.Save());File.WriteAllText(Path.Combine(folder,entry.Name+".xml"),SafeTextureXml.Ydd(f,folder));}if(entry.Name.EndsWith(".ytd")){var f=new YtdFile();f.Load(data,entry);File.WriteAllBytes(Path.Combine(folder,entry.Name),f.Save());File.WriteAllText(Path.Combine(folder,entry.Name+".xml"),SafeTextureXml.Ytd(f,folder));}}
  Console.WriteLine(ped+": extracted "+selected.Length+" files");
 }
}

if(command=="animations"){
 GTA5Keys.LoadFromPath(input);var entries=new List<RpfFileEntry>();
 foreach(var archive in Enumerable.Range(0,23).Select(i=>"x64"+(char)(97+i)+".rpf").Append("update/update.rpf").Append("update/x64/dlcpacks/mpbattle/dlc.rpf")){if(!File.Exists(Path.Combine(input,archive)))continue;var rpf=new RpfFile(Path.Combine(input,archive),archive);rpf.ScanStructure(null,e=>Console.Error.WriteLine(e));Walk(rpf,entries);}
 var names=entries.Where(e=>e.Name.EndsWith(".ycd")&&(e.Name.Contains("multiplayer")||e.Name.Contains("wave")||e.Name.Contains("uncle_disco")||e.Name.Contains("podium_dancers"))).Select(e=>new{e.Name,e.Path}).ToArray();File.WriteAllText(Path.Combine(output,"animation-catalog.json"),JsonSerializer.Serialize(names,new JsonSerializerOptions{WriteIndented=true}));
 var clips=new List<object>();var clipNames=new List<object>();
 foreach(var e in entries.Where(e=>e.Name.EndsWith(".ycd")&&(new[]{"move_m@multiplayer.ycd","move_f@multiplayer.ycd","move_m@generic.ycd","move_m@casual@a.ycd"}.Contains(e.Name)||e.Name.Contains("podium_dancers")||e.Name.Contains("intcelebration")&&(e.Name.Contains("wave")||e.Name.Contains("uncle_disco")||e.Name.Contains("podium_dancers"))))){var ycd=new YcdFile();ycd.Load(e.File.ExtractFile(e),e);foreach(var c in ycd.ClipMapEntries){if(e.Name.Contains("podium_dancers")&&!c.Clip.ShortName.Contains("hi_dance_facedj_17_v2"))continue;var parts=new List<(Animation anim,Func<float,float> time)>();float duration=0;if(c.Clip is ClipAnimation one&&one.Animation!=null){duration=(one.EndTime-one.StartTime)/Math.Max(.0001f,Math.Abs(one.Rate));parts.Add((one.Animation,t=>one.GetPlaybackTime(t)));}else if(c.Clip is ClipAnimationList list){duration=list.Duration;foreach(var entry in list.Animations)if(entry.Animation!=null)parts.Add((entry.Animation,t=>entry.GetPlaybackTime(t)));}if(parts.Count==0||duration<=0)continue;
 var count=Math.Clamp((int)Math.Ceiling(duration*30)+1,2,1801);var times=Enumerable.Range(0,count).Select(i=>i*duration/(count-1)).ToArray();var tracks=new Dictionary<string,object>();clipNames.Add(new{dictionary=e.Name,name=c.Clip.ShortName,duration});
 foreach(var part in parts){var anim=part.anim;for(int bi=0;bi<(anim.BoneIds?.data_items?.Length??0);bi++){var bone=anim.BoneIds.data_items[bi];if(bone.Track>2)continue;var values=new List<float>();for(int fi=0;fi<count;fi++){var t=Math.Clamp(part.time(times[fi]),0,Math.Max(0,anim.Duration-.0001f));var frame=anim.GetFramePosition(t);if(bone.Track==1){var q=anim.EvaluateQuaternion(frame,bi,true);values.AddRange(new[]{q.X,q.Y,q.Z,q.W});}else{var v=anim.EvaluateVector4(frame,bi,true);values.AddRange(new[]{v.X,v.Y,v.Z});}}tracks[bone.BoneId+"_"+bone.Track]=new{tag=bone.BoneId,kind=bone.Track,times,values};}}
 clips.Add(new{dictionary=e.Name,name=c.Clip.ShortName,duration,tracks=tracks.Values.ToArray()});}}
 File.WriteAllText(Path.Combine(output,"clips.json"),JsonSerializer.Serialize(clips));File.WriteAllText(Path.Combine(output,"clip-names.json"),JsonSerializer.Serialize(clipNames,new JsonSerializerOptions{WriteIndented=true}));File.WriteAllText(Path.Combine(output,"animation-sampling-v2.json"),"{\"version\":2}");Console.WriteLine("Extracted "+clips.Count+" real animation clips");
}
if(command=="decode"){
 var ext=Path.GetExtension(input).ToLowerInvariant();var bytes=File.ReadAllBytes(input);string xml;
 var version=BitConverter.ToUInt32(bytes,4);RpfManager.IsGen9=(ext==".ydd"&&version==159)||(ext==".ytd"&&version==5)||(ext==".yft"&&version==171);
 if(ext==".ydd"){var f=new YddFile();f.Load(bytes);xml=SafeTextureXml.Ydd(f,output);}
 else if(ext==".ytd"){var f=new YtdFile();f.Load(bytes);xml=SafeTextureXml.Ytd(f,output);}
 else if(ext==".ymt"){var f=new YmtFile();if(bytes.Length>=4&&System.Text.Encoding.ASCII.GetString(bytes,0,4)=="RSC7")f.Load(bytes);else f.Load(bytes,new RpfBinaryFileEntry{Name=Path.GetFileName(input)});string filename;xml=MetaXml.GetXml(f,out filename);}
 else if(ext==".yft"){var f=new YftFile();f.Load(bytes);SafeTextures(f.Fragment.Drawable?.ShaderGroup?.TextureDictionary?.Textures?.data_items);xml=SafeTextureXml.Yft(f,output);}
 else if(ext==".yld"){var f=new YldFile();RpfFile.LoadResourceFile(f,bytes,8);xml=YldXml.GetXml(f,output);}
 else throw new Exception("Supported native files: YDD, YTD, YFT");
 File.WriteAllText(Path.Combine(output,Path.GetFileName(input)+".xml"),xml);Console.WriteLine("Decoded "+Path.GetFileName(input));
}
if(command=="encode-rbf"){
 var document=new System.Xml.XmlDocument();document.Load(input);var file=XmlRbf.GetRbf(document);var bytes=file.Save();File.WriteAllBytes(Path.Combine(output,Path.GetFileNameWithoutExtension(input)),bytes);var check=new YmtFile();check.Load(bytes,new RpfBinaryFileEntry{Name=Path.GetFileNameWithoutExtension(input)});string name;File.WriteAllText(Path.Combine(output,"validation.xml"),MetaXml.GetXml(check,out name));
}
if(command is "encode" or "encode-enhanced"){
 RpfManager.IsGen9=command=="encode-enhanced";
 var xml=File.ReadAllText(input);var folder=Path.GetDirectoryName(input);var name=Path.GetFileNameWithoutExtension(input);byte[] bytes;
 if(name.EndsWith(".ydd"))bytes=DecodeWorker.EncodeDrawableDictionary(xml,folder,args.Length>3&&command=="encode"?args[3]:null);
 else if(name.EndsWith(".ytd"))bytes=DecodeWorker.EncodeTextureDictionary(xml,folder);
 else if(name.EndsWith(".ymt")){var document=new System.Xml.XmlDocument();document.LoadXml(xml);var meta=XmlMeta.GetMeta(document);meta.Name=document.DocumentElement.GetAttribute("name");bytes=ResourceBuilder.Build(meta,2);var check=new YmtFile();check.Load(bytes);string filename;File.WriteAllText(Path.Combine(output,name+".validation.xml"),MetaXml.GetXml(check,out filename));}
 else if(name.EndsWith(".yft")){var file=XmlYft.GetYft(xml,folder);bytes=file.Save();var check=new YftFile();check.Load(bytes);}
 else if(name.EndsWith(".yld")){var file=XmlYld.GetYld(xml,folder);bytes=file.Save();}
 else throw new Exception("Supported native outputs: YDD, YTD, YMT");
 File.WriteAllBytes(Path.Combine(output,name),bytes);Console.WriteLine("Encoded and reloaded "+name);
}
