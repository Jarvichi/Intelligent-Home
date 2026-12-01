"""BMW and Mini cars through the cardata custom integration (the Mini). Patterns are GUESSES from entity names seen on 1 Dec 2026; confirm them when you add the car."""
NAME = 'bmw_cardata'
LABEL = 'BMW / Mini (cardata)'
WHERE = 'Custom integration custom_components/cardata.'
FUEL = 'electric'
CONFIRMED = False
HINTS = {
    'battery': [r'^sensor\..*(battery|state_of_charge|soc)'],
    'range': [r'^sensor\..*(remaining_range|allowed_mileage|_range)'],
    'odometer': [r'^sensor\..*(odometer|mileage)'],
    'charging': [r'^sensor\..*charging_status$'],
    'history': [r'^sensor\..*charging_history$'],
}
ACTIONS = {}
