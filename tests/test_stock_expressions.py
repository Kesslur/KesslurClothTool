import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import stock_assets as stock

class StockExpressionTests(unittest.TestCase):
 def test_profiles_are_collection_drawable_and_gender_specific_and_cached(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);(root/'stock').mkdir();(root/'stock/stock-catalog.json').write_text('{}')
   entries={name:{'component':component,'drawable':drawable,'asset':{'space':space}}for name,component,drawable,space in [('heel','feet',0,'MP_F_FREEMODE_01'),('flat','feet',16,'mp_f_freemode_01'),('adjusted','feet',1,'mp_f_freemode_01'),('zero','feet',2,'mp_f_freemode_01'),('other','feet',0,'another_collection'),('hat','p_head',0,'mp_f_freemode_01')]}
   def bridge(command,game,folder):
    self.assertEqual(command,'stock-expressions');(folder/'expressions.json').write_text(json.dumps({'collections':{'mp_f_freemode_01':{'drawables':[0,1,2],'lifts':{'1':.05,'2':0},'lift':.1,'expression':4}}}))
   with patch.object(stock,'catalog'),patch.object(stock,'_MODEL_INDEX',entries),patch.object(stock,'_EXPRESSION_STAMP',None),patch.object(stock,'_EXPRESSIONS',{}),patch.object(stock.native,'DEFAULTS',root/'defaults'),patch.object(stock.native,'find_game_installation',return_value=root),patch.object(stock.native,'bridge',side_effect=bridge)as call:
    self.assertEqual(stock.render_expression('heel','female'),{'heelOffset':.1,'heelExpression':4})
    self.assertEqual(stock.render_expression('adjusted','female'),{'heelOffset':.05,'heelExpression':4})
    self.assertEqual(stock.render_expression('zero','female'),{'heelOffset':0,'heelExpression':4})
    for identity,gender in [('heel','male'),('flat','female'),('other','female'),('hat','female'),('missing','female')]:self.assertEqual(stock.render_expression(identity,gender),{})
    self.assertEqual(stock.render_expression('heel','female')['heelOffset'],.1);self.assertEqual(call.call_count,1)
    stock._EXPRESSION_STAMP=None
    self.assertEqual(stock.render_expression('heel','female')['heelOffset'],.1);self.assertEqual(call.call_count,1)

if __name__=='__main__':unittest.main()
