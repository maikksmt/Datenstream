---
name: project-architecture
description: Architektur und Modulgrenzen von Datenstream prüfen oder erweitern; verwenden bei neuen Modulen, Abhängigkeiten und technischen Entscheidungen.
---
# Architekturworkflow

## Vorbedingungen

Lies AGENTS.md, aktuellen Codebaum, Lockfiles, betroffene Tests und
[Architektur](../../../docs/ARCHITECTURE.md). Nicht von einem leeren Repository
ausgehen, nur weil der ursprüngliche Auftrag ein Starter-Kit erwähnt.

## Vorgehen

1. Ziel und betroffene Anforderungs-IDs bestimmen.
2. Prüfen, ob vorhandene Fachservices/Adapter das Problem bereits lösen.
3. Kleinsten tragfähigen Schnitt wählen: Fachmodell, Adapter, Query/API, Dashboard.
4. Technologieänderungen an offizieller versionsbezogener Dokumentation prüfen.
5. Nur wesentliche Abweichungen als ADR festhalten, bestehende Entscheidungen erhalten.
6. Eine vertikale, testbare Umsetzung planen; Aufgaben klar nach Dateibesitz trennen.

## Grenzen

Keine Microservices, neue Broker, generischen Datenmodelle oder dynamischen
Plugins ohne belegten Bedarf. Fachlichkeit nicht zugunsten einer universellen
Datenabstraktion verlieren. Dokumentation ersetzt keine Implementierung.

## Ergebnis

Kurze Entscheidung mit Alternativen, betroffenen Dateien und ausführbaren
Akzeptanztests. Offene Punkte und konkreten nächsten Schritt in PROGRESS.md
festhalten. Beim reinen Review keine ungefragten Architekturumbauten.
