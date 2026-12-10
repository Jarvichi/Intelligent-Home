import json
import pathlib
import sys
import unittest

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'app'))
import bus_alert

class Resp:
    status=200
    def __init__(self,body):self.body=json.dumps(body).encode()
    def read(self,n=-1):return self.body
    def __enter__(self):return self
    def __exit__(self,*a):return False

class Opener:
    def __init__(self,answers):self.answers=answers;self.urls=[]
    def open(self,req,timeout=0):
        self.urls.append(req.full_url);a=self.answers.pop(0)
        if isinstance(a,Exception):raise a
        return Resp(a)

def answer(etas,live=True,window=True):
    return {'ok':True,'data':{'live':live,'window_open':window,'buses':[{'eta_min':e} for e in etas]}}
def make(answers,stops=None):
    return bus_alert.Bus('http://x:8870','tok','30',stops or ['STOPA:inbound:Example Road'],opener=Opener(answers))

class BusAlert(unittest.TestCase):
    def test_minutes_and_stop(self):
        a=make([answer([12.4,30])]).read()
        self.assertEqual(a['kind'],'bus');self.assertEqual(a['title'],'Today’s bus is 12 minutes away from Example Road bus stop');self.assertEqual(a['short'],'Bus: 12 min');self.assertFalse(a['dismissible'])
    def test_one_minute_and_due(self):
        self.assertIn('1 minute away',make([answer([1])]).read()['title'])
        self.assertEqual(make([answer([0])]).read()['short'],'Bus: due')
    def test_soonest_of_stops(self):
        b=make([answer([20]),answer([9])],['STOPA:inbound:One','STOPB:inbound:Two'])
        self.assertIn('9 minutes away from Two',b.read()['title'])
    def test_not_live_or_outside_window(self):
        self.assertIsNone(make([answer([5],live=False)]).read())
        self.assertIsNone(make([answer([5],window=False)]).read())
    def test_no_eta_or_too_far_or_down(self):
        self.assertIsNone(make([{'data':{'live':True,'window_open':True,'buses':[{'eta_min':None}]}}]).read())
        self.assertIsNone(make([answer([200])]).read())
        self.assertIsNone(make([OSError()]).read())
    def test_not_configured(self):
        self.assertIsNone(bus_alert.Bus('','','',[]).read())
        self.assertIsNone(bus_alert.Bus('http://x','','30',['STOPA:inbound']).read())
    def test_bad_stop_lines_ignored(self):
        self.assertEqual(bus_alert.parse_stops(['bad','A!:inbound','STOPA:sideways','STOPA:outbound']),[('STOPA','outbound','')])
    def test_deck(self):
        r=answer([7]);r['data']['buses'][0]['deck']='double'
        a=make([r]).read();self.assertEqual(a['title'],'Today’s bus is a double deck and is 7 minutes away from Example Road bus stop');self.assertEqual(a['short'],'Bus: double deck, 7 min')
        r=answer([7]);r['data']['buses'][0]['deck']='weird'
        self.assertEqual(make([r]).read()['short'],'Bus: 7 min')
    def test_query(self):
        b=make([answer([5])]);b.read()
        self.assertIn('route=30&stop=STOPA&direction=inbound',b.opener.urls[0])

if __name__=='__main__':unittest.main()
