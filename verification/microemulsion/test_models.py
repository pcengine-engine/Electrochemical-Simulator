"""Exercise scientific policy and reuse of the existing phase operator."""
import json
from pathlib import Path
import unittest

import numpy as np

from electrochem.generalized.policy import GeneralizedRequest, authorize_request
from electrochem.microemulsion.execution import solve
from electrochem.microemulsion.policy import Configuration, PHASES, SPECIES, prepare
from electrochem.multiphase import exchange_generator

ROOT = Path(__file__).resolve().parents[2] / "examples" / "microemulsion"


def request(name):
    return json.loads((ROOT / (name + ".json")).read_text(encoding="utf-8"))


def reviewed(name):
    authorization = authorize_request(GeneralizedRequest.model_validate(request(name)))
    return Configuration.from_json(authorization.configuration_json)


class Models(unittest.TestCase):
    def test_distinct_topologies_and_stationary_partition(self):
        for name, connected in (("oil_in_water", {"water"}), ("water_in_oil", {"oil"}),
                                ("bicontinuous", set(PHASES))):
            with self.subTest(name=name):
                q = reviewed(name)
                cfg, m = prepare(q)
                environments = cfg["transport"]["environments"]
                self.assertEqual({m["phase_by_environment"][env]
                                  for env, d in m["effective_axial_diffusivity_m2_s"]["oxidized"].items()
                                  if d > 0}, connected)
                if q.droplet_bins:
                    for row, bin_ in zip(m["interfaces"], q.droplet_bins, strict=True):
                        self.assertEqual(row["radius_m"], bin_.radius.si_value)
                        drop = row["oil" if name == "oil_in_water" else "water"]
                        self.assertAlmostEqual(row["area_density_m2_m3"] * row["radius_m"],
                                               3 * m["environment_fractions"][drop])
                for s in SPECIES:
                    eq = [env["fraction"] * env[f"partition_{s}"] for env in environments]
                    operator = exchange_generator(cfg, s)
                    np.testing.assert_allclose(operator.sum(axis=0), 0, atol=1e-14)
                    np.testing.assert_allclose(operator @ eq, 0, atol=1e-14)

    def test_impermeable_reduced_species_and_wrong_electrode(self):
        q = reviewed("oil_in_water")
        q.reduced.water_basis_transfer.value = 0
        cfg, m = prepare(q)
        np.testing.assert_array_equal(exchange_generator(cfg, "reduced"), 0)
        diagnostics, arrays = solve(cfg, m)
        self.assertTrue(diagnostics["passed"])
        np.testing.assert_array_equal(arrays["interphase_flux_mol_m2_s"][..., 1], 0)
        q.electrode_phase = "oil"
        with self.assertRaisesRegex(ValueError, "continuous water"):
            prepare(q)

    def test_rejects_incompatible_scope(self):
        for key, value, message in (("electrons", 2, "Charge balance"),
                                    ("bicontinuous_area_density", None, "requires area density"),
                                    ("water", {"identity": "water", "fraction": {
                                        "value": .9, "basis": "volume_fraction", "units": "1"}}, "sum to one")):
            with self.subTest(key=key):
                payload = request("bicontinuous")
                payload["configuration"][key] = value
                with self.assertRaisesRegex(ValueError, message):
                    authorize_request(GeneralizedRequest.model_validate(payload))
        payload = request("water_in_oil")
        payload["assumed_consent"] = False
        with self.assertRaisesRegex(ValueError, "assumption consent"):
            authorize_request(GeneralizedRequest.model_validate(payload))
        payload = request("oil_in_water")
        payload["configuration"]["source"]["conditions"]["temperature_K"] = 320
        with self.assertRaisesRegex(ValueError, "common assumed-input source"):
            authorize_request(GeneralizedRequest.model_validate(payload))


if __name__ == "__main__":
    unittest.main()
