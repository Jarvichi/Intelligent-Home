"""Polestar through the polestar_api HACS integration. Patterns are GUESSES: the car is not delivered yet (due 23 Dec 2026), so no real entity ids have been seen. Check them then."""
NAME = 'polestar_api'
LABEL = 'Polestar (polestar_api)'
WHERE = 'HACS custom integration custom_components/polestar_api.'
FUEL = 'electric'
CONFIRMED = False
HINTS = {
    'battery': [r'^sensor\..*(battery_charge_level|battery_level|state_of_charge)'],
    'range': [r'^sensor\..*(estimated_range|range)'],
    'odometer': [r'^sensor\..*odometer'],
    'charging': [r'^sensor\..*charging_(status|state)', r'^sensor\..*charger_connection'],
    'time_to_full': [r'^sensor\..*(estimated_charging_time|time_to_full)'],
    'charge_limit': [r'^sensor\..*(charge_limit|target_soc)'],
    'cable': [r'^sensor\..*charger_connection'],
    'tyre_fl': [r'^sensor\..*tyre_pressure_front_left'], 'tyre_fr': [r'^sensor\..*tyre_pressure_front_right'],
    'tyre_rl': [r'^sensor\..*tyre_pressure_rear_left'], 'tyre_rr': [r'^sensor\..*tyre_pressure_rear_right'],
}
ACTIONS = {}
