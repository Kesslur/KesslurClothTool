"""Compare already aligned GTA/app captures without rescaling or editing originals."""
from pathlib import Path
import argparse,json,math,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'vendor/python'))
from PIL import Image,ImageChops

def compare(game,preview,roi=None):
 with Image.open(game)as original,Image.open(preview)as candidate:
  if original.size!=candidate.size:raise ValueError('Captures must have identical dimensions; align cameras and capture sizes first')
  width,height=original.size
  if roi is None:roi=(0,0,width,height)
  left,top,right,bottom=roi
  if not(0<=left<right<=width and 0<=top<bottom<=height):raise ValueError('Clothing region is outside the capture')
  a=original.convert('RGB').crop(roi);b=candidate.convert('RGB').crop(roi);diff=ImageChops.difference(a,b);histogram=diff.histogram();count=a.width*a.height;channels=count*3
  total=sum((i%256)*n for i,n in enumerate(histogram));squares=sum((i%256)**2*n for i,n in enumerate(histogram));maximum=max(i%256 for i,n in enumerate(histogram)if n)
  exact=sum(1 for pixel in (diff.get_flattened_data()if hasattr(diff,'get_flattened_data')else diff.getdata())if pixel==(0,0,0))
  return {'region':list(roi),'pixels':count,'meanAbsoluteChannelError':total/channels,'rootMeanSquareChannelError':math.sqrt(squares/channels),'maxChannelError':maximum,'identicalPixelPercent':100*exact/count,'requiresMatchedCameraPoseLightingAndGameSettings':True,'establishesUniversalGameParity':False}
if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('game',type=Path);parser.add_argument('preview',type=Path);parser.add_argument('--roi',type=int,nargs=4,metavar=('LEFT','TOP','RIGHT','BOTTOM'));parser.add_argument('--output',type=Path);args=parser.parse_args()
 try:result=compare(args.game,args.preview,args.roi)
 except (ValueError,OSError)as error:parser.error(str(error))
 value=json.dumps(result,indent=2);print(value)
 if args.output:args.output.write_text(value,encoding='utf-8')
