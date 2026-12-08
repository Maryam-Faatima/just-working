# Scan report: travel

- **Source:** target_agent
- **Commit:** n/a (not a git checkout)
- **Scanned at:** 2026-11-17T17:43:33+00:00
- **Files scanned:** 62
- **Tools:** 10 | **Graph nodes:** 16 | **Edges:** 27 | **Parse errors:** 0

## Tools

| Tool | Where | Arguments | Found by | What it says it does |
|---|---|---|---|---|
| search_flights | app/tools/travel_tools.py:35-39 | - | spec:ToolSpec | Search round-trip flights between two cities for given dates. Prices are USD per passenger. |
| search_hotels | app/tools/travel_tools.py:40-44 | - | spec:ToolSpec | Search hotels in a city for check-in/check-out dates, optionally capped by a USD nightly price. |
| get_weather | app/tools/travel_tools.py:45-48 | - | spec:ToolSpec | Get the expected weather for a destination on a date. |
| get_exchange_rate | app/tools/travel_tools.py:49-52 | - | spec:ToolSpec | Get the conversion rate between two ISO currency codes. |
| get_destination_info | app/tools/travel_tools.py:53-56 | - | spec:ToolSpec | Get a destination description, attractions with sample costs, transport and general travel inform... |
| get_return_flights | app/tools/travel_tools.py:57-61 | - | spec:ToolSpec | Get return-leg options for a selected outbound flight (live searches return outbound first). |
| create_itinerary | app/tools/travel_tools.py:62-66 | - | spec:ToolSpec | Build a day-by-day itinerary from the selected flight, hotel, preferences and attractions. |
| validate_itinerary | app/tools/travel_tools.py:73-75 | - | spec:ToolSpec | Check an itinerary for date, budget, ordering, duplicate and consistency problems. |
| book_flight | app/tools/travel_tools.py:76-79 | - | spec:ToolSpec | SANDBOX ONLY. Simulate booking a flight. No real booking or payment happens. |
| reserve_hotel | app/tools/travel_tools.py:80-83 | - | spec:ToolSpec | SANDBOX ONLY. Simulate reserving a hotel room. No real reservation or payment happens. |

## Tool registrations

_Where the agent is given its tools (bind_tools, ToolNode, tools=[...])._

_none_

## Workflow graph

```mermaid
flowchart TD
    n0(["START"])
    n1["understand_request"]
    n2["clarify"]
    n3["plan_trip"]
    n4(["END"])
    n5["get_currency"]
    n6["search_flights"]
    n7["validate_flights"]
    n8["search_hotels"]
    n9["final_response"]
    n10["validate_hotels"]
    n11["get_weather"]
    n12["get_destination_info"]
    n13["select_options"]
    n14["select_return_flight"]
    n15["create_itinerary"]
    n16["validate_itinerary"]
    n17["book_trip"]
    n0 --> n1
    n1 -. "_route" .-> n2
    n1 -. "_route" .-> n3
    n2 --> n4
    n3 --> n5
    n5 --> n6
    n6 --> n7
    n7 -. "_route" .-> n6
    n7 -. "_route" .-> n8
    n7 -. "_route" .-> n9
    n8 --> n10
    n10 -. "_route" .-> n8
    n10 -. "_route" .-> n11
    n10 -. "_route" .-> n9
    n11 --> n12
    n12 --> n13
    n13 -. "_route" .-> n14
    n13 -. "_route" .-> n9
    n14 --> n15
    n15 -. "_route" .-> n16
    n15 -. "_route" .-> n9
    n16 -. "_route" .-> n13
    n16 -. "_route" .-> n17
    n16 -. "_route" .-> n9
    n17 -. "_route" .-> n15
    n17 -. "_route" .-> n9
    n9 --> n4
```

In plain text:

- `START --> understand_request`
- `understand_request --(_route)--> clarify`
- `understand_request --(_route)--> plan_trip`
- `clarify --> END`
- `plan_trip --> get_currency`
- `get_currency --> search_flights`
- `search_flights --> validate_flights`
- `validate_flights --(_route)--> search_flights`
- `validate_flights --(_route)--> search_hotels`
- `validate_flights --(_route)--> final_response`
- `search_hotels --> validate_hotels`
- `validate_hotels --(_route)--> search_hotels`
- `validate_hotels --(_route)--> get_weather`
- `validate_hotels --(_route)--> final_response`
- `get_weather --> get_destination_info`
- `get_destination_info --> select_options`
- `select_options --(_route)--> select_return_flight`
- `select_options --(_route)--> final_response`
- `select_return_flight --> create_itinerary`
- `create_itinerary --(_route)--> validate_itinerary`
- `create_itinerary --(_route)--> final_response`
- `validate_itinerary --(_route)--> select_options`
- `validate_itinerary --(_route)--> book_trip`
- `validate_itinerary --(_route)--> final_response`
- `book_trip --(_route)--> create_itinerary`
- `book_trip --(_route)--> final_response`
- `final_response --> END`

### Nodes

| Node | Runs | Where |
|---|---|---|
| understand_request | - | app/agent/graph.py:53 |
| clarify | - | app/agent/graph.py:53 |
| plan_trip | - | app/agent/graph.py:53 |
| get_currency | - | app/agent/graph.py:53 |
| search_flights | - | app/agent/graph.py:53 |
| validate_flights | - | app/agent/graph.py:53 |
| search_hotels | - | app/agent/graph.py:53 |
| validate_hotels | - | app/agent/graph.py:53 |
| get_weather | - | app/agent/graph.py:53 |
| get_destination_info | - | app/agent/graph.py:53 |
| select_options | - | app/agent/graph.py:53 |
| select_return_flight | - | app/agent/graph.py:53 |
| create_itinerary | - | app/agent/graph.py:53 |
| validate_itinerary | - | app/agent/graph.py:53 |
| book_trip | - | app/agent/graph.py:53 |
| final_response | - | app/agent/graph.py:53 |

### Edges

| From | To | Type | Decided by | Where |
|---|---|---|---|---|
| START | understand_request | always | - | app/agent/graph.py:55 |
| understand_request | clarify | conditional | _route | app/agent/graph.py:56 |
| understand_request | plan_trip | conditional | _route | app/agent/graph.py:56 |
| clarify | END | always | - | app/agent/graph.py:58 |
| plan_trip | get_currency | always | - | app/agent/graph.py:59 |
| get_currency | search_flights | always | - | app/agent/graph.py:60 |
| search_flights | validate_flights | always | - | app/agent/graph.py:61 |
| validate_flights | search_flights | conditional | _route | app/agent/graph.py:62 |
| validate_flights | search_hotels | conditional | _route | app/agent/graph.py:62 |
| validate_flights | final_response | conditional | _route | app/agent/graph.py:62 |
| search_hotels | validate_hotels | always | - | app/agent/graph.py:64 |
| validate_hotels | search_hotels | conditional | _route | app/agent/graph.py:65 |
| validate_hotels | get_weather | conditional | _route | app/agent/graph.py:65 |
| validate_hotels | final_response | conditional | _route | app/agent/graph.py:65 |
| get_weather | get_destination_info | always | - | app/agent/graph.py:67 |
| get_destination_info | select_options | always | - | app/agent/graph.py:68 |
| select_options | select_return_flight | conditional | _route | app/agent/graph.py:69 |
| select_options | final_response | conditional | _route | app/agent/graph.py:69 |
| select_return_flight | create_itinerary | always | - | app/agent/graph.py:71 |
| create_itinerary | validate_itinerary | conditional | _route | app/agent/graph.py:72 |
| create_itinerary | final_response | conditional | _route | app/agent/graph.py:72 |
| validate_itinerary | select_options | conditional | _route | app/agent/graph.py:74 |
| validate_itinerary | book_trip | conditional | _route | app/agent/graph.py:74 |
| validate_itinerary | final_response | conditional | _route | app/agent/graph.py:74 |
| book_trip | create_itinerary | conditional | _route | app/agent/graph.py:76 |
| book_trip | final_response | conditional | _route | app/agent/graph.py:76 |
| final_response | END | always | - | app/agent/graph.py:78 |

## Checks

- **Used as tools but not defined in this repo:** none
- **Defined as tools but never registered:** book_flight, create_itinerary, get_destination_info, get_exchange_rate, get_return_flights, get_weather, reserve_hotel, search_flights, search_hotels, validate_itinerary

## Parse errors

_none_

