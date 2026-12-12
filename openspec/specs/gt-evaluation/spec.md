# gt-evaluation Specification

## Purpose

Provide a read-only GT library evaluation dashboard and API comparing System, Human and AI six-dimension annotations without mutating stored samples or review evidence.

## Requirements

### Requirement: Read-only three-way agreement dashboard
The system SHALL provide a GT library entry to a read-only System, Human and AI comparison dashboard and API without changing stored samples or annotation evidence.

#### Scenario: Independent annotation sources
- **WHEN** an ordinary GT sample is evaluated
- **THEN** system grades come from the current GT rating view, AI grades from labels, and human grades only from the latest unresolved human review
- **AND** invalid or absent human JSON is treated as missing annotation

#### Scenario: Honest denominators
- **WHEN** one annotator has only partial grades
- **THEN** that sample is excluded from six-dimension exact agreement and three-way full agreement
- **AND** commonly filled dimensions remain comparable unless complete-human filtering is enabled

#### Scenario: Filter and inspect differences
- **WHEN** a user selects scope, market, pair, dimension, difference-only, complete-human or search filters
- **THEN** the API returns validated filters, coverage, pair metrics, exclusive three-way buckets and sorted comparable samples
- **AND** the dashboard highlights differences in the active pair and links to original detail pages

#### Scenario: Offline holdout evaluation
- **WHEN** tests evaluate the test or combined scope
- **THEN** holdout rows are replaced by synthetic fixtures and no network or production database is used
