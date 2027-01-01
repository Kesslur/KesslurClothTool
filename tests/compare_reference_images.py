"""Report matched-camera foreground error without modifying reference images."""
from pathlib import Path
import argparse,json,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'vendor/python'))
from PIL import Image,ImageChops,ImageStat

def compare(reference,before,after):
 images=[Image.open(path).convert('RGB')for path in [reference,before,after]]
 try:
  if len({image.size for image in images})!=1:raise ValueError('Images must have identical native dimensions')
  def foreground(image):
   red,green,blue=image.split()
   return ImageChops.lighter(ImageChops.lighter(red,green),blue).point(lambda value:255 if value else 0)
  mask=ImageChops.multiply(foreground(images[1]),foreground(images[2]))
  count=mask.histogram()[255]*3
  old=sum(ImageStat.Stat(ImageChops.difference(images[0],images[1]),mask).sum)
  new=sum(ImageStat.Stat(ImageChops.difference(images[0],images[2]),mask).sum)
  if not count:raise ValueError('No common nonblack app foreground')
  return {'scope':'common nonblack app foreground','width':images[0].width,'height':images[0].height,'channels':count,'beforeMAE':old/count,'afterMAE':new/count,'errorReductionPercent':100*(old-new)/old if old else None}
 finally:
  for image in images:image.close()

if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__)
 for name in ['reference','before','after']:parser.add_argument(name,type=Path)
 parser.add_argument('--output',type=Path)
 args=parser.parse_args();result=compare(args.reference,args.before,args.after);text=json.dumps(result,indent=2)
 if args.output:args.output.write_text(text,encoding='utf-8')
 print(text)
