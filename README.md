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

## Example cards

The examples below use custom cards that can be installed from HACS: `auto-entities`, `multiple-entity-row` and `bubble-card`. They show pickups from all configured addresses; add a filter on `entity_id` to limit them to one address.

### Auto-entities + multiple-entity-row

Shows next 5 pickups with days to pickup and date, sorted by days to pickup.

![Min Renovasjon Example](docs/card_example_1.png)

<details>
    <summary>Show yaml</summary>

```yaml
type: custom:auto-entities
card:
  type: entities
  show_header_toggle: false
  state_color: false
  title: Renovasjon
sort:
  method: attribute
  attribute: days_to_pickup
  numeric: true
  reverse: false
  count: 5
  ignore_case: true
filter:
  include:
    - domain: sensor
      attributes:
        days_to_pickup: ">=0"
      options:
        entity: this.entity_id
        type: custom:multiple-entity-row
        show_state: false
        entities:
          - attribute: formatted_date
            styles:
              width: 120px
              text-align: center
            name: Neste
          - attribute: days_to_pickup
            styles:
              width: 100px
              text-align: center
            name: Dager til
```

</details>

### Auto-entities + bubble-card

Shows next 5 pickups with days to pickup and date, sorted by days to pickup.

![Min Renovasjon Example](docs/card_example_2.png)

<details>
    <summary>Show yaml</summary>

```yaml
type: custom:auto-entities
card:
  type: vertical-stack
card_param: cards
filter:
  include:
    - domain: sensor
      attributes:
        days_to_pickup: ">=0"
      options:
        type: custom:bubble-card
        card_type: button
        button_type: state
        grid_options:
          columns: 12
          rows: 1
        card_layout: normal
        sub_button:
          - entity: this.entity_id
            show_attribute: true
            attribute: days_to_pickup
            show_icon: false
            show_background: false
            name: Dager til tømming
            show_name: true
        styles: |
          ha-card {
            --bubble-button-icon-background-color: rgba(12,120,50,0.5) !important;
          }
sort:
  method: attribute
  attribute: days_to_pickup
  numeric: true
  reverse: false
  count: 5
  ignore_case: true
```

</details>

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
