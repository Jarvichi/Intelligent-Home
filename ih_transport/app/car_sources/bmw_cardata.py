"""BMW and Mini cars through the cardata custom integration (the Mini). Patterns are GUESSES from entity names seen on 1 Dec 2026; confirm them when you add the car."""
NAME = 'bmw_cardata'
LABEL = 'BMW / Mini (cardata)'
WHERE = 'Custom integration custom_components/cardata.'
FUEL = 'electric'
CONFIRMED = False
HINTS = {
    'allowed_mileage': [r'^sensor\..*allowed_mileage$'],
    'battery': [r'^sensor\..*battery_hv_state_of_charge$', r'^sensor\..*(battery|state_of_charge|soc)'],
    'range': [r'^sensor\..*range_ev_remaining_range$', r'^sensor\..*(remaining_range|_range)'],
    'odometer': [r'^sensor\..*vehicle_mileage$', r'^sensor\..*(odometer|mileage)'],
    'charging': [r'^sensor\..*charging_status$'],
    'history': [r'^sensor\..*charging_history$'],
    'cable': [r'^sensor\..*charging_port_plug_state$', r'^sensor\..*plug_state'],
    'charge_limit': [r'^sensor\..*(battery_ev_)?target_state_of_charge$'],
    'time_to_full': [r'^sensor\..*time_to_full_charge$'],
    'voltage_12v': [r'^sensor\..*battery_voltage_12v$'],
    'doors': [r'^sensor\..*doors_overall_state$'],
    'door_fl': [r'^binary_sensor\..*door_state_front_driver$'], 'door_fr': [r'^binary_sensor\..*door_state_front_passenger$'],
    'door_rl': [r'^binary_sensor\..*door_state_rear_driver$'], 'door_rr': [r'^binary_sensor\..*door_state_rear_passenger$'],
    'window_fl': [r'^binary_sensor\..*window_open_front_driver$'], 'window_fr': [r'^binary_sensor\..*window_open_front_passenger$'],
    'window_rl': [r'^binary_sensor\..*window_open_rear_driver$'], 'window_rr': [r'^binary_sensor\..*window_open_rear_passenger$'],
    'boot': [r'^binary_sensor\..*tailgate_door_state$'], 'bonnet': [r'^binary_sensor\..*hood_state$'],
    'tyre_fl': [r'^sensor\..*tire_pressure_front_left$'], 'tyre_fr': [r'^sensor\..*tire_pressure_front_right$'],
    'tyre_rl': [r'^sensor\..*tire_pressure_rear_left$'], 'tyre_rr': [r'^sensor\..*tire_pressure_rear_right$'],
    'tyre_target_fl': [r'^sensor\..*tire_pressure_target_front_left$'], 'tyre_target_fr': [r'^sensor\..*tire_pressure_target_front_right$'],
    'tyre_target_rl': [r'^sensor\..*tire_pressure_target_rear_left$'], 'tyre_target_rr': [r'^sensor\..*tire_pressure_target_rear_right$'],
}
ACTIONS = {}
