
#### Graph size

```cypher
MATCH (n) RETURN labels(n)[0] AS label, count(*) AS n ORDER BY label
```

| label | n |
|---|---|
| Domain | 3 |
| Run | 149 |
| Tool | 43 |

#### Most-used tools per domain (number of successful runs that used it)

```cypher
MATCH (r:Run)-[:USED]->(t:Tool) WITH t.domain AS domain, t.real_name AS tool, count(r) AS runs ORDER BY domain, runs DESC WITH domain, collect({tool: tool, runs: runs})[0..5] AS top UNWIND top AS x RETURN domain, x.tool AS tool, x.runs AS runs
```

| domain | tool | runs |
|---|---|---|
| airline | get_reservation_details | 68 |
| airline | get_user_details | 68 |
| airline | transfer_to_human_agents | 38 |
| airline | search_direct_flight | 25 |
| airline | update_reservation_flights | 19 |
| retail | get_order_details | 81 |
| retail | get_user_details | 80 |
| retail | find_user_id_by_name_zip | 74 |
| retail | get_product_details | 50 |
| retail | exchange_delivered_order_items | 23 |

#### Strongest FOLLOWED_BY edges (excluding repeats of the same tool)

```cypher
MATCH (a:Tool)-[f:FOLLOWED_BY]->(b:Tool) WHERE a <> b RETURN a.name AS from, b.name AS to, f.n AS n ORDER BY n DESC LIMIT 10
```

| from | to | n |
|---|---|---|
| retail_get_user_details | retail_get_order_details | 76 |
| retail_find_user_id_by_name_zip | retail_get_user_details | 65 |
| airline_get_user_details | airline_get_reservation_details | 61 |
| retail_get_order_details | retail_get_product_details | 37 |
| airline_get_reservation_details | airline_search_direct_flight | 23 |
| retail_get_product_details | retail_exchange_delivered_order_items | 22 |
| airline_get_reservation_details | airline_transfer_to_human_agents | 16 |
| retail_get_product_details | retail_modify_pending_order_items | 13 |
| retail_get_order_details | retail_return_delivered_order_items | 13 |
| airline_get_reservation_details | airline_get_flight_status | 11 |

#### Most common 3-tool chains

```cypher
MATCH (a:Tool)-[f:FOLLOWED_BY]->(b:Tool)-[g:FOLLOWED_BY]->(c:Tool) WHERE a <> b AND b <> c AND a <> c RETURN a.real_name + ' -> ' + b.real_name + ' -> ' + c.real_name AS chain, a.domain AS domain, CASE WHEN f.n < g.n THEN f.n ELSE g.n END AS min_count ORDER BY min_count DESC LIMIT 8
```

| chain | domain | min_count |
|---|---|---|
| find_user_id_by_name_zip -> get_user_details -> get_order_details | retail | 65 |
| get_user_details -> get_order_details -> get_product_details | retail | 37 |
| get_user_details -> get_reservation_details -> search_direct_flight | airline | 23 |
| get_order_details -> get_product_details -> exchange_delivered_order_items | retail | 22 |
| get_user_details -> get_reservation_details -> transfer_to_human_agents | airline | 16 |
| get_order_details -> get_product_details -> modify_pending_order_items | retail | 13 |
| get_user_details -> get_order_details -> return_delivered_order_items | retail | 13 |
| get_user_details -> get_reservation_details -> get_flight_status | airline | 11 |

#### Tools never used by a successful run

```cypher
MATCH (t:Tool) WHERE t.domain <> 'telecom' AND NOT EXISTS { MATCH (:Run)-[:USED]->(t) } RETURN t.name AS tool ORDER BY tool
```

| tool |
|---|
| airline_send_certificate |
| airline_update_reservation_passengers |
| retail_modify_pending_order_payment |

#### Cross-domain USED edges (a run used another domain's tool)

```cypher
MATCH (r:Run)-[:USED]->(t:Tool) WHERE r.domain <> t.domain RETURN r.domain AS run_domain, t.name AS tool, count(*) AS runs
```

| run_domain | tool | runs |
|---|---|---|
| retail | airline_calculate | 6 |
| airline | retail_get_user_details | 3 |
| airline | retail_transfer_to_human_agents | 1 |
