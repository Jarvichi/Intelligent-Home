import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'bridge'))
import assistant_bridge as B

STATE = {'state': 'cloudy', 'attributes': {'temperature': 4.8, 'temperature_unit': '°C', 'humidity': 88, 'wind_speed': 19.1,
                                           'wind_speed_unit': 'km/h', 'wind_bearing': 122.9}}
MET = {'daily': [{'datetime': '2026-11-27T12:00:00+00:00', 'condition': 'rainy', 'temperature': 10.0, 'templow': 5.1,
                  'precipitation': 5.2, 'precipitation_probability': 100, 'wind_speed': 14.8}],
       'hourly': [{'datetime': '2026-11-26T21:00:00+00:00', 'condition': 'cloudy', 'temperature': 4.7, 'precipitation_probability': 0, 'wind_speed': 10.8}]}
HA_DAILY = [{'datetime': '2026-11-27T12:00:00+00:00', 'condition': 'rainy', 'temperature': 10.8, 'templow': 6.4, 'precipitation': 8.4, 'wind_speed': 26.3}]


class WeatherText(unittest.TestCase):
    def test_now(self):
        t = B.weather_text(STATE, [], [], MET, 'now')
        self.assertIn('cloudy, 4.8', t); self.assertIn('SE', t); self.assertIn('weather.forecast_home', t)

    def test_week_uses_met_office(self):
        t = B.weather_text(STATE, HA_DAILY, [], MET, 'week', '2026-11-26T20:00:00')
        self.assertIn('(Met Office)', t); self.assertIn('rain chance 100%', t)

    def test_week_falls_back_when_met_empty(self):
        t = B.weather_text(STATE, HA_DAILY, [], {'daily': []}, 'week', '2026-11-26T20:00:00')
        self.assertIn('no usable forecast', t); self.assertIn('(weather.forecast_home)', t); self.assertIn('rain chance n/a', t)

    def test_week_falls_back_when_met_old(self):
        old = {'daily': [dict(MET['daily'][0], datetime='2026-11-01T12:00:00+00:00')]}
        self.assertIn('no usable forecast', B.weather_text(STATE, HA_DAILY, [], old, 'week', '2026-11-26T20:00:00'))

    def test_today_hourly(self):
        t = B.weather_text(STATE, [], [], MET, 'today', '2026-11-26T20:00:00')
        self.assertIn('21:00 cloudy', t); self.assertIn('Met Office', t)

    def test_no_data(self):
        self.assertIn('no hourly data', B.weather_text(STATE, [], [], {}, 'today'))


if __name__ == '__main__':
    unittest.main()
