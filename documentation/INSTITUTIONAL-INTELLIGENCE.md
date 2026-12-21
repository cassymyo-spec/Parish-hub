# Institutional Intelligence

## Phase 1: foundation and overview

The `institutional_intelligence` Django application is a read-only analytics layer. It reads from existing Parish Hub applications and must not duplicate their transactional records.

### Access and scope

- The dashboard requires `reports.view`.
- Every organisational filter is built from `accessible_parishes(user)`.
- Diocese, deanery, parish and outstation filters are validated against that accessible hierarchy before being applied.
- Hierarchical oversight remains read-only; the module does not grant additional write permissions.

### Phase 1 indicators

- Organisational coverage: accessible dioceses, active deaneries, active parishes and active outstations.
- Membership: registered, active, moved, deceased and newly registered members.
- Demographic coverage: recorded gender counts and missing demographic fields.
- Distribution: membership by parish and outstation, including members not assigned to an outstation.

New registrations use the selected date range. Registered and active membership are current-state counts and are not historically reconstructed. This distinction must remain visible in future reports.

## Catholic sacramental classification for future sacramental analytics

The Catholic Church recognises seven sacraments: Baptism, Confirmation, Eucharist, Penance and Reconciliation, Anointing of the Sick, Holy Orders and Matrimony. First Communion is the first reception of the Eucharist; it is a pastoral/statistical milestone within the Eucharist, not an eighth sacrament. Ordination is the sacramental celebration of Holy Orders. The three degrees are diaconate, presbyterate (priesthood) and episcopate (bishop).

Parish Hub reporting categories should therefore include:

- Baptism
- First Communion (Eucharist)
- Confirmation
- Matrimony
- Holy Orders / Ordination, with the degree recorded (deacon, priest or bishop)
- Reconciliation, where parish records are maintained
- Anointing of the Sick, where parish records are maintained

Funerals must be reported separately under Funeral and Pastoral Rites, not as a sacrament.

## Future implementation rules

- Financial intelligence must distinguish expected contributions from receipts actually received.
- Sacramental analytics must distinguish event milestones (such as First Communion) from the seven sacramental categories.
- Missing data must not be represented as zero.
- Aggregations must be permission-scoped and query-efficient; report generation should move to background tasks as volumes grow.
- Exports and insights must show their date range, organisational scope and generation timestamp.
