# Call graph: travel

| Functions | Resolved calls | Agent calls | External calls | Unresolved calls |
|---|---|---|---|---|
| 241 | 416 | 0 | 317 | 659 |

## Component interactions (workflow step to tools)

| Step | Function | Reaches tools | Path |
|---|---|---|---|
| understand_request | _route | none |  |
| clarify | (function not found) | none |  |
| plan_trip | (function not found) | none |  |
| get_currency | (function not found) | none |  |
| search_flights | (function not found) | none |  |
| validate_flights | _route | none |  |
| search_hotels | (function not found) | none |  |
| validate_hotels | _route | none |  |
| get_weather | (function not found) | none |  |
| get_destination_info | (function not found) | none |  |
| select_options | _route | none |  |
| select_return_flight | (function not found) | none |  |
| create_itinerary | _route | none |  |
| validate_itinerary | _route | none |  |
| book_trip | _route | none |  |
| final_response | (function not found) | none |  |

## Diagram

```mermaid
flowchart LR
    n0[["step: understand_request"]]
    n1["_route"]
    n2[["step: clarify"]]
    n3[["step: plan_trip"]]
    n4[["step: get_currency"]]
    n5[["step: search_flights"]]
    n6[["step: validate_flights"]]
    n7[["step: search_hotels"]]
    n8[["step: validate_hotels"]]
    n9[["step: get_weather"]]
    n10[["step: get_destination_info"]]
    n11[["step: select_options"]]
    n12[["step: select_return_flight"]]
    n13[["step: create_itinerary"]]
    n14[["step: validate_itinerary"]]
    n15[["step: book_trip"]]
    n16[["step: final_response"]]
    n0 --> n1
    n11 --> n1
    n13 --> n1
    n14 --> n1
    n15 --> n1
    n6 --> n1
    n8 --> n1
```

## Unresolved calls (659)

| In function | Call | Line | Why |
|---|---|---|---|
| AgentContext.llm_json | self.llm.generate_json | 32 | call through an attribute of self |
| AgentContext.llm_json | self.tracer.llm | 34 | call through an attribute of self |
| AgentContext.llm_json | self.tracer.llm | 36 | call through an attribute of self |
| AgentContext.llm_text | self.llm.generate_text | 42 | call through an attribute of self |
| AgentContext.llm_text | self.tracer.llm | 44 | call through an attribute of self |
| AgentContext.llm_text | self.tracer.llm | 46 | call through an attribute of self |
| Acc.call | self.attempts.get | 82 | call through an attribute of self |
| Acc.call | self.ctx.executor.execute | 83 | call through an attribute of self |
| Acc.call | self.trace.append | 86 | call through an attribute of self |
| Acc.call | self.ctx.tracer.tool_events()[-1].model_dump | 86 | receiver is an expression |
| Acc.call | self.ctx.tracer.tool_events | 86 | call through an attribute of self |
| Acc.can_retry | self.ctx.policy.can_retry | 90 | call through an attribute of self |
| Acc.recover | self.attempts.get | 93 | call through an attribute of self |
| Acc.recover | self.recovery.append | 94 | call through an attribute of self |
| Acc.recover | self.ctx.tracer.recovery | 95 | call through an attribute of self |
| Acc.notice | self.notices.append | 100 | call through an attribute of self |
| Acc.call_with_retry | self.ctx.policy.action_for_error | 109 | call through an attribute of self |
| Acc.update | out.update | 117 | call on a local variable or parameter |
| graph_node | ctx.tracer.node_start | 125 | call on a local variable or parameter |
| graph_node | update.pop | 131 | call on a local variable or parameter |
| graph_node | update.pop | 132 | call on a local variable or parameter |
| graph_node | ctx.tracer.node_end | 134 | call on a local variable or parameter |
| graph_node | fn | 127 | name not found |
| graph_node | ctx.tracer.node_end | 129 | call on a local variable or parameter |
| safe_resolve | ctx.cities.resolve_city | 170 | call through an attribute of an instance |
| understand_request | ctx.cities.known_cities | 184 | call through an attribute of an instance |
| understand_request | today.isoformat | 186 | call on a local variable or parameter |
| understand_request | raw.get | 202 | call on a local variable or parameter |
| understand_request | raw.get | 209 | call on a local variable or parameter |
| understand_request | prefs_raw.items | 211 | call on a local variable or parameter |
| understand_request | ov.get | 216 | call on a local variable or parameter |
| understand_request | raw.get | 216 | call on a local variable or parameter |
| understand_request | ov.get | 217 | call on a local variable or parameter |
| understand_request | raw.get | 217 | call on a local variable or parameter |
| understand_request | ov.get | 218 | call on a local variable or parameter |
| understand_request | ov.get | 219 | call on a local variable or parameter |
| understand_request | ov.get | 220 | call on a local variable or parameter |
| understand_request | raw.get | 220 | call on a local variable or parameter |
| understand_request | ov.get | 221 | call on a local variable or parameter |
| understand_request | raw.get | 221 | call on a local variable or parameter |
| understand_request | (ov.get('currency') or raw.get('currency') or 'USD').upper | 222 | receiver is an expression |
| understand_request | ov.get | 222 | call on a local variable or parameter |
| understand_request | raw.get | 222 | call on a local variable or parameter |
| understand_request | raw.get | 223 | call on a local variable or parameter |
| understand_request | missing.append | 241 | call on a local variable or parameter |
| understand_request | reasons.append | 242 | call on a local variable or parameter |
| understand_request | missing.append | 244 | call on a local variable or parameter |
| understand_request | reasons.append | 245 | call on a local variable or parameter |
| understand_request | missing.append | 247 | call on a local variable or parameter |
| understand_request | raw.get | 248 | call on a local variable or parameter |

_609 more in callgraph.json_

## Limitations

- Direct calls only: foo(), self.foo(), module.foo(), Class.foo(), tool.invoke().
- Calls on local variables, parameters, call results and attributes of self are reported as unresolved unless the variable has a known type (see below).
- Types are only known from a single constructor call (x = Foo()) or a parameter annotation (x: Foo). Dynamic dispatch cannot be decided from source.
- Nested functions are not nodes of their own, their calls belong to the enclosing function.
- Calls to a repo class without __init__, and to builtins, are not recorded.
- Imports are matched to files under the repo root only. Anything else counts as external.
