"""Volkswagen group cars through the vag_connect custom integration (T-Roc). Patterns checked against real entities on 1 Dec 2026."""
NAME = 'vag_connect'
LABEL = 'Volkswagen (vag_connect)'
WHERE = 'Custom integration custom_components/vag_connect. Entity ids look like sensor.garage_t_roc_<thing>.'
FUEL = 'petrol'
CONFIRMED = True
HINTS = {
    'allowed_mileage': [r'^sensor\..*allowed_mileage$'],
    'fuel': [r'^sensor\..*_fuel_level$'],
    'range': [r'^sensor\..*(?<!secondary_engine)_range$'],
    'odometer': [r'^sensor\..*_odometer$'],
    'lock_state': [r'^binary_sensor\..*_doors_locked$'],
    'doors': [r'^binary_sensor\..*_doors_open$'],
    'windows': [r'^binary_sensor\..*_windows_open$'],
    'boot': [r'^binary_sensor\..*_trunk_open$'],
    'bonnet': [r'^binary_sensor\..*_hood_open$'],
    'service_due': [r'^sensor\..*_service_in$'],
    'oil_level': [r'^sensor\..*_oil_level_percent$'],
    'doors_secured': [r'^binary_sensor\..*_all_closures_secured$'],
    'door_fl': [r'^binary_sensor\..*_door_front_left$'], 'door_fr': [r'^binary_sensor\..*_door_front_right$'],
    'door_rl': [r'^binary_sensor\..*_door_rear_left$'], 'door_rr': [r'^binary_sensor\..*_door_rear_right$'],
    'since_refuel': [r'^sensor\..*_distance_since_refuelling$'],
    'oil_change_in': [r'^sensor\..*_oil_change_in$'],
    'service_in': [r'^sensor\..*_service_in$'],
}
ACTIONS = {'lock': [r'^lock\..*_central_locking$']}
