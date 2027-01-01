# ADR-016: Enable Multi-AZ RDS and the ElastiCache replica for failover tests

## Status
Accepted

## Context

Phase 3 moved the data layer to RDS PostgreSQL (`db.t3.micro`) and ElastiCache Redis (`cache.t3.micro`, cluster mode disabled). Failover behavior can only be tested with a standby: Multi-AZ for RDS, a replica with automatic failover for ElastiCache. Both add a second instance's cost.

## Decision

The standing configuration is single-AZ RDS and a single-node ElastiCache. For failover tests, Multi-AZ and the replica are enabled with a Terraform change.

## Consequences

- The deployed Phase 3 system is not highly available at the data layer.
- Failover results describe the temporary configuration. RDS "started" to "completed" took 19.8, 34.8, 34.7 and 55.0 s across four runs, and the AZ shown by the API lagged the event by minutes.
- Each test cycle costs a modification window before the test and again after it.
- The tests found a real defect (the app didn't recover after a failover, ADR-013 and ADR-014) that the standing configuration would never have exposed.

## Alternatives considered

- **Keep Multi-AZ permanently.** Matches production, but doubles the RDS instance cost.
- **Skip failover testing.** Cheaper, but the defect above would have shipped unnoticed.
- **Test with a read replica promotion.** A different mechanism from a Multi-AZ failover, so it wouldn't exercise the same DNS and connection behavior.
