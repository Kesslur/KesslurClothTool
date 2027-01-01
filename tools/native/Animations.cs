using CodeWalker.GameFiles;
using System.Text.Json;
using System.Text.RegularExpressions;
using System.Security.Cryptography;
using System.Text;
static class AnimationTools {
 static void Walk(RpfFile f,List<RpfFileEntry> all){if(f.AllEntries!=null)all.AddRange(f.AllEntries.OfType<RpfFileEntry>());if(f.Children!=null)foreach(var c in f.Children)Walk(c,all);}
 static RpfFile Open(string game,string relative){var root=Path.GetFullPath(game)+Path.DirectorySeparatorChar;var path=Path.GetFullPath(Path.Combine(game,relative));if(!path.StartsWith(root,StringComparison.OrdinalIgnoreCase))throw new Exception("Invalid archive path");var f=new RpfFile(path,relative);f.ScanStructure(null,e=>Console.Error.WriteLine(e));return f;}
 public static void Run(string command,string input,string output){
 var request=JsonDocument.Parse(File.ReadAllText(input)).RootElement;var game=request.GetProperty("game").GetString();GTA5Keys.LoadFromPath(game);
 if(command=="animation-catalog"){
  var archives=Enumerable.Range(0,23).Select(i=>"x64"+(char)(97+i)+".rpf").Append("update/update.rpf").ToList();var dlc=Path.Combine(game,"update","x64","dlcpacks");if(Directory.Exists(dlc))archives.AddRange(Directory.GetDirectories(dlc).Select(p=>"update/x64/dlcpacks/"+Path.GetFileName(p)+"/dlc.rpf").OrderBy(p=>Regex.Replace(p,@"\d+",m=>m.Value.PadLeft(6,'0'))));
  var found=new Dictionary<string,object>(StringComparer.OrdinalIgnoreCase);
  foreach(var archive in archives){if(!File.Exists(Path.Combine(game,archive)))continue;var entries=new List<RpfFileEntry>();Walk(Open(game,archive),entries);foreach(var e in entries.Where(e=>e.Name.EndsWith(".ycd",StringComparison.OrdinalIgnoreCase))){var id=Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(archive+"|"+e.Path))).ToLowerInvariant();found[e.Name]=new{id,archive,path=e.Path,dictionary=e.Name};}}
  File.WriteAllText(Path.Combine(output,"catalog.json"),JsonSerializer.Serialize(found.Values));return;
 }
 var entries2=new List<RpfFileEntry>();Walk(Open(game,request.GetProperty("archive").GetString()),entries2);var selected=entries2.FirstOrDefault(e=>e.Path.Equals(request.GetProperty("path").GetString(),StringComparison.OrdinalIgnoreCase))??throw new Exception("Animation dictionary no longer exists");var ycd=new YcdFile();ycd.Load(selected.File.ExtractFile(selected),selected);
 if(command=="animation-names"){var names=ycd.ClipMapEntries.Select(c=>c.Clip.ShortName).Where(n=>!string.IsNullOrWhiteSpace(n)).Distinct().OrderBy(n=>n).ToArray();File.WriteAllText(Path.Combine(output,"names.json"),JsonSerializer.Serialize(names));return;}
 foreach(var c in ycd.ClipMapEntries){if(c.Clip.ShortName!=request.GetProperty("clip").GetString())continue;
 var parts=new List<(Animation anim,Func<float,float> time)>();float duration=0;if(c.Clip is ClipAnimation one&&one.Animation!=null){duration=(one.EndTime-one.StartTime)/Math.Max(.0001f,Math.Abs(one.Rate));parts.Add((one.Animation,t=>one.GetPlaybackTime(t)));}else if(c.Clip is ClipAnimationList list){duration=list.Duration;foreach(var entry in list.Animations)if(entry.Animation!=null)parts.Add((entry.Animation,t=>entry.GetPlaybackTime(t)));}if(parts.Count==0||duration<=0)continue;
 var count=Math.Clamp((int)Math.Ceiling(duration*30)+1,2,1801);var times=Enumerable.Range(0,count).Select(i=>i*duration/(count-1)).ToArray();var tracks=new Dictionary<string,object>();
 foreach(var part in parts){var anim=part.anim;for(int bi=0;bi<(anim.BoneIds?.data_items?.Length??0);bi++){var bone=anim.BoneIds.data_items[bi];if(bone.Track>2)continue;var values=new List<float>();for(int fi=0;fi<count;fi++){var t=Math.Clamp(part.time(times[fi]),0,Math.Max(0,anim.Duration-.0001f));var frame=anim.GetFramePosition(t);if(bone.Track==1){var q=anim.EvaluateQuaternion(frame,bi,true);values.AddRange(new[]{q.X,q.Y,q.Z,q.W});}else{var v=anim.EvaluateVector4(frame,bi,true);values.AddRange(new[]{v.X,v.Y,v.Z});}}tracks[bone.BoneId+"_"+bone.Track]=new{tag=bone.BoneId,kind=bone.Track,times,values};}}
 File.WriteAllText(Path.Combine(output,"clip.json"),JsonSerializer.Serialize(new{dictionary=selected.Name,name=c.Clip.ShortName,duration,tracks=tracks.Values.ToArray()}));return;
 }
 throw new Exception("No playable tracks were found in the selected clip");
 }
}
