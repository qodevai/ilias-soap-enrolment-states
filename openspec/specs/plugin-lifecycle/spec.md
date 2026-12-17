# plugin-lifecycle Specification

## Purpose
How the EnrolmentStates plugin is installed with the ILIAS setup command line and how an uninstall removes all of its data.

## Requirements

### Requirement: Install with the ILIAS setup command line
An administrator SHALL be able to install and activate the plugin with the documented steps and the ILIAS setup command
line. After that the four methods appear in the WSDL.

#### Scenario: First installation
- **WHEN** an administrator follows the install steps of the README on ILIAS 10.11 or 10.13
- **THEN** the plugin is active, its table exists and the WSDL lists the four methods
- **AND** the ILIAS login page works

#### Scenario: Install command runs again
- **WHEN** the install command runs on a system where the plugin is installed
- **THEN** it succeeds and no row is lost

#### Scenario: Table is left over
- **WHEN** `enrsoap_log` exists and the plugin is not registered in ILIAS
- **THEN** the install fails with an error, and the README names the manual cleanup

### Requirement: Uninstall removes all data of the plugin
Uninstalling the plugin SHALL remove its table and its sequence. No other table SHALL change apart from the ILIAS plugin
registration.

#### Scenario: Uninstall
- **WHEN** an administrator uninstalls the plugin
- **THEN** the table and the sequence are gone and the WSDL no longer lists the methods
- **AND** the ILIAS login page works

#### Scenario: Install again after uninstall
- **WHEN** an administrator installs the plugin again
- **THEN** the table is empty and the methods work
