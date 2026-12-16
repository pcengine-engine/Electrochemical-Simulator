"""Scientific claim boundaries for the local Beta workbench."""

CONTRACT = {
    "release": "PHYSIMESH Electrochemical Beta 0.1",
    "execution_scope": "Exact closed synthetic homogeneous single-pair reference",
    "approved_use": "Exploratory internal numerics under explicit input and qualification consent",
    "model": "Planar concentration transport and concentration-form Butler–Volmer kinetics",
    "uncertainty_scope": "Hypothetical synthetic input factors under the existing bounded policies",
    "qualification_status": "QUALIFICATION_OPEN",
    "experimental_validity": "NOT_VALIDATED",
    "predictive_authorized": False,
    "open_scientific_limits": [
        "Complete parameter ranking and numerical applicability of all sensitivity indices",
        "Original sampled-peak convergence for two off-nominal anodic elasticities",
        "Tight extrema and continuum numerical enclosures",
        "Independent measured validation of an authorized physical model",
    ],
}
