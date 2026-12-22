# Min Renovasjon

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)

<a href="https://buymeacoffee.com/audunsimonp" target="_blank"><img src="https://www.buymeacoffee.com/assets/img/custom_images/white_img.png" alt="Buy Me A Coffee" style="height: auto !important;width: auto !important;" ></a>

Home Assistant integration of the norwegian Min Renovasjon app.

## Installation
Under HACS -> Integrations, add custom repository "https://github.com/eyesoft/home_assistant_min_renovasjon/" with Category "Integration". 

Search for repository "Min Renovasjon" and download it. Restart Home Assistant.

Go to Settings > Integrations and Add Integration "Min Renovasjon". Type in address to search, e.g. "Min gate 12, 0153" (street address comma zipcode).

If more than one address matches, pick yours from the list. Then choose the fractions to create sensors for, and optionally a date format. No restart is needed.

## Usage
- Each fraction gets a sensor with the date of the next pickup. Attributes include `days_to_pickup`, `date_next_pickup` and `pickup_days` (all dates).
- A calendar entity lists all pickups as all-day events.
- Under the integration, click Configure to change fractions or the date format. The integration reloads by itself.
- Several addresses can be added. Use "Reconfigure" to change the address of an existing entry.
- If the date format is empty ("None") the sensors are real date sensors. Otherwise the state is a text formatted with the chosen format, e.g. `%d/%m/%Y`.
- Diagnostics can be downloaded from the integration page. The address is redacted.

## Upgrade
Version 3.0.0 migrates existing entries automatically. Sensor entity ids and history are kept, but the entities are now grouped under a "Min Renovasjon" device and are named after it, e.g. "Min Renovasjon Restavfall". Settings in `configuration.yaml` are no longer supported.

Requires Home Assistant 2024.12 or newer. Take a backup before upgrading: after the migration the entries can't be used by older versions of the integration.

### From version pre 2.0.0
Install component and configure it as described under Installation. 

If everything work as before, the old integration "min_renovasjon" and sensor "min_renovasjon" can be deleted from configuration.yaml

## Development
```
pip install -r requirements_test.txt
pytest
```
