# SafeSewer AI — Architecture Specification

## 1. High-Level Architectural Pattern
SafeSewer AI is structured around a decoupled, service-oriented architecture:
1. **Frontend Presentation Layer:** React 18 single-page application built with Vite and TypeScript, featuring Lucide icons, Recharts for time-series and categorical analytics, and Leaflet for geospatial OpenStreetMap views.
2. **Backend API & Service Layer:** Modular Flask REST application organized into dedicated services:
   - `auth`: Cryptographic JWT issuance, validation, and role-based decorator enforcement.
   - `routes`: RESTful resource routes for complaints, jobs, equipment, sensors, alerts, and audit logs.
   - `ai/sewer_classifier`: ONNX Runtime convolutional inference pipeline and explainable visual feature extractor.
   - `services/prioritization`: Deterministic, explainable multi-factor priority calculator.
   - `services/safety_monitor`: Confined-space atmospheric evaluator enforcing OSHA 1910.146 safety thresholds.
   - `services/reports`: Analytical KPI aggregator and auditable CSV generator.
3. **Data Persistence Layer:** SQLAlchemy 2.0 object-relational mapping supporting SQLite for rapid local evaluation and PostgreSQL 16 for production deployments.
4. **Real-Time Telemetry Layer:** Flask-SocketIO event dispatcher broadcasting sensor readings and threshold-crossing alerts to connected client dashboards.

## 2. Component Diagram
```mermaid
flowchart TD
    Client[React 18 SPA] -->|HTTPS / REST API| Gateway[Flask REST Blueprint]
    Client <-->|WebSocket Events| Socket[Flask-SocketIO Dispatcher]

    subgraph CoreServices[Core Business Services]
        Gateway --> Auth[JWT & RBAC Security Engine]
        Gateway --> PrioritySvc[Multi-Factor Prioritization Service]
        Gateway --> SafetySvc[OSHA Atmospheric Interlock Service]
        Gateway --> ReportSvc[Operational Analytics & CSV Exporter]
    end

    subgraph AIPipeline[Computer Vision Service]
        Gateway --> CVClassifier[SewerNet-Mobile-v1 Engine]
        CVClassifier --> ONNXRuntime[ONNX Runtime CPU Session]
        CVClassifier --> FeatureMetrics[Visual Gradient & Texture Extractor]
    end

    subgraph DataStorage[Persistence & File Storage]
        Gateway --> DB[(SQLAlchemy: SQLite / PostgreSQL)]
        Gateway --> FileStore[Secure Validated Evidence Storage]
    end
```

## 3. Security Architecture
- **Authentication:** PyJWT tokens with configurable expiration (default 8 hours), verified cryptographically on every protected endpoint.
- **Passwords:** PBKDF2:SHA-256 with 600,000 hash iterations.
- **Role-Based Access Control (RBAC):** Server-enforced decorators (`@roles('resident', 'operator', 'supervisor', 'administrator')`). Client-supplied role claims are never trusted.
- **File Integrity:** Magic byte signature inspection (`\x89PNG`, `\xff\xd8\xff`, `RIFF`), Pillow decompression verification, and 5MB size ceiling.
- **Audit Logging:** Security-relevant operations (logins, priority overrides, job state changes, denied entries, AI reviews) are permanently recorded in the `AuditEvent` table.
