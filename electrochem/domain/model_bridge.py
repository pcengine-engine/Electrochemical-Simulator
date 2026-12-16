"""Read-only legacy projection; does not change or execute configuration."""
from .adapters import adapt_config
from .morphology import migrate_legacy_phase

def legacy_assessment(config):
    r=adapt_config(config)
    return migrate_legacy_phase(r.formulation,r.phase)
