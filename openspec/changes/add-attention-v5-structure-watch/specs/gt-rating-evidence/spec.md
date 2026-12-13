## ADDED Requirements

### Requirement: Frozen structure watch comparison
The shadow report SHALL compare both policies on identical release-bound GT system records using a read-only database connection without deriving independent rounds from touch counts.

#### Scenario: Compact system card
- **WHEN** the frozen card lacks clean PT rounds
- **THEN** show missing rounds, cutoff and both unchanged horizons without writing ratings or annotations
