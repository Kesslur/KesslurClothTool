"""Single-pass 7z and RAR decoding with size limits and entry CRC checks."""
from pathlib import Path
import subprocess,tempfile,threading,zlib
import work_progress
DECODER=Path(__file__).resolve().parent/'tools/archive/7zr.exe'
RAR_DECODER=DECODER.with_name('7z.exe')

def listing(path,decoder=DECODER,format_name='7z'):
 from archives import clean_path,MAX_ARCHIVE_ENTRIES,MAX_FILE,MAX_FILE_GIB,MAX_TOTAL,ARCHIVE_COUNT_ERROR,ARCHIVE_TOTAL_ERROR
 try:result=subprocess.run([str(decoder),'l','-slt','-ba','-sccUTF-8','-p-',str(Path(path).resolve())],stdin=subprocess.DEVNULL,capture_output=True,timeout=120,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
 except subprocess.TimeoutExpired as error:
  raise ValueError(f'Reading the {format_name} directory took too long. Extract this pack to a folder and import that folder instead.')from error
 if result.returncode:raise ValueError(f'Could not read {format_name} archive: '+result.stderr.decode('utf-8','replace')[-400:])
 rows=[];row={}
 for line in result.stdout.decode('utf-8-sig','strict').splitlines()+['']:
  if not line:
   if row:rows.append(row);row={}
  elif ' = 'in line:
   key,value=line.split(' = ',1)
   if key in row:raise ValueError(f'Ambiguous {format_name} directory entry')
   row[key]=value
  else:raise ValueError(f'Unreadable {format_name} directory entry')
 if len(rows)>MAX_ARCHIVE_ENTRIES:raise ValueError(ARCHIVE_COUNT_ERROR)
 total=0;files=[]
 for row in rows:
  name=row.get('Path','');directory=row.get('Folder')=='+'or row.get('Attributes','').startswith('D')
  size=int(row.get('Size','0'))
  if not name and directory and not size:continue
  name=clean_path(name)
  if any(row.get(key) for key in ('Symbolic Link','Hard Link','Copy Link'))or 'L'in row.get('Attributes',''):raise ValueError('Archive links are not supported')
  if row.get('Alternate Stream')=='+':raise ValueError('Archive alternate streams are not supported')
  if row.get('Encrypted')=='+':raise ValueError(f'Password-protected {format_name} packs are not supported')
  if directory:continue
  if size<0:raise ValueError(f'{name} has an invalid archive size.')
  if size>MAX_FILE:raise ValueError(f'{name} exceeds the {MAX_FILE_GIB} GiB per-file import limit.')
  total+=size
  if total>MAX_TOTAL:raise ValueError(ARCHIVE_TOTAL_ERROR)
  files.append({'name':name,'size':size,'crc':int(row['CRC'],16)if row.get('CRC')else None})
 return files

class EntryStream:
 def __init__(self,pipe,size,crc,progress):self.pipe=pipe;self.remaining=size;self.expected=crc;self.crc=0;self.progress=progress
 def read(self,count=-1):
  if not self.remaining:return b''
  data=self.pipe.read(min(self.remaining,1048576 if count<0 else count))
  if not data:raise ValueError('The archive ended before an entry was complete')
  self.remaining-=len(data);self.crc=zlib.crc32(data,self.crc);self.progress(len(data))
  if not self.remaining and self.expected is not None and self.crc!=self.expected:raise ValueError('Archive entry checksum mismatch; the pack is damaged or entry order is inconsistent')
  return data

def read(path,sink,cancelled,stream_sink=None,*,extensions=None,rar=False):
 from archives import EXTENSIONS,NESTED_ARCHIVES
 from contextlib import nullcontext
 extensions=EXTENSIONS if extensions is None else extensions
 if cancelled():raise ValueError('Import cancelled')
 decoder,format_name=(RAR_DECODER,'RAR') if rar else (DECODER,'7z')
 work_progress.update(f'Reading {format_name} directory',0,1);files=listing(path,decoder,format_name);expected=sum(row['size']for row in files if Path(row['name']).suffix.lower()in extensions);completed=0;results=[];seen=set()
 nested=any(Path(row['name']).suffix.lower() in NESTED_ARCHIVES & extensions for row in files)
 if not expected:raise ValueError(f'No supported clothing files were found in the {format_name} archive')
 flags=getattr(subprocess,'CREATE_NO_WINDOW',0)
 with tempfile.TemporaryFile()as errors:
  process=subprocess.Popen([str(decoder),'x','-so','-bso0','-bsp0','-bse2','-y','-p-',str(Path(path).resolve())],stdout=subprocess.PIPE,stdin=subprocess.DEVNULL,stderr=errors,creationflags=flags);done=threading.Event()
  def monitor():
   while not done.wait(.1):
    if cancelled():
     if process.poll()is None:process.kill()
     return
  threading.Thread(target=monitor,daemon=True).start()
  try:
   for row in files:
    if cancelled():raise ValueError('Import cancelled')
    name=row['name'];supported=Path(name).suffix.lower()in extensions
    if name.casefold()in seen:raise ValueError('The archive contains duplicate paths: '+name)
    seen.add(name.casefold())
    def progress(size):
     nonlocal completed
     if supported:
      completed+=size
      with work_progress.phase(0,45) if nested else nullcontext():
       work_progress.update('Extracting '+Path(name).name,completed,expected)
    stream=EntryStream(process.stdout,row['size'],row['crc'],progress)
    def chunks():
     while stream.remaining:
      if cancelled():raise ValueError('Import cancelled')
      yield stream.read(1048576)
    if not supported:
     for _ in chunks():pass
     continue
    if stream_sink:
     result=stream_sink(Path(name).name,chunks())
    else:
     with tempfile.TemporaryDirectory(prefix='clothroom-7z-')as tmp:
      target=Path(tmp)/'asset'
      with target.open('wb')as output:output.writelines(chunks())
      result=sink(Path(name).name,target)if sink else target.read_bytes()
    results.append((name,result))
   process.wait(timeout=60)
   if process.stdout.read(1):raise ValueError(f'{format_name} output contains unexpected extra file data')
   if process.returncode:
    errors.seek(0);raise ValueError(f'Could not extract {format_name} archive: '+errors.read()[-400:].decode('utf-8','replace'))
  except subprocess.TimeoutExpired as error:
   raise ValueError(f'Finishing {format_name} extraction took too long. Extract this pack to a folder and import that folder instead.')from error
  finally:
   done.set()
   if process.poll()is None:process.kill();process.wait()
   process.stdout.close()
 return results
