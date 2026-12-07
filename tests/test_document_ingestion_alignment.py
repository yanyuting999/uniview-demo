"""Regression tests for current-version ingestion alignment."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.services import document_ingestion as ingestion
from src.services import uniview


class DocumentIngestionAlignmentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.data_path = self.root / "graph.json"
        shutil.copy2(Path("data/demo10_graph.json"), self.data_path)
        self.data = json.loads(self.data_path.read_text(encoding="utf-8"))
        self.drafts = patch.object(ingestion, "DRAFT_DIR", self.root / "drafts")
        self.deltas = patch.object(ingestion, "DELTA_DIR", self.root / "deltas")
        self.drafts.start(); self.deltas.start()

    def tearDown(self):
        self.drafts.stop(); self.deltas.stop(); self.tmp.cleanup()

    def test_registered_ids_align_new_instances_and_attribute_triples(self):
        text = (
            "R-SOUTH flows into R-LOW. S-SOUTH is located on R-SOUTH. "
            "F-22 is located on R-SOUTH. R-SOUTH has a reach length of 3.3 km."
        )
        proposal = {
            "entities": [
                {"label": "R-SOUTH", "class_id": "RiverReach", "evidence": "R-SOUTH flows into R-LOW."},
                {"label": "S-SOUTH", "class_id": "MonitoringStation", "evidence": "S-SOUTH is located on R-SOUTH."},
                {"label": "F-22", "class_id": "Facility", "evidence": "F-22 is located on R-SOUTH."},
            ],
            "relations": [
                {"subject": "R-SOUTH", "predicate": "flowsInto", "object": "R-LOW", "evidence": "R-SOUTH flows into R-LOW."},
                {"subject": "S-SOUTH", "predicate": "locatedOn", "object": "R-SOUTH", "evidence": "S-SOUTH is located on R-SOUTH."},
                {"subject": "F-22", "predicate": "locatedOn", "object": "R-SOUTH", "evidence": "F-22 is located on R-SOUTH."},
            ],
            "attributes": [{"subject": "R-SOUTH", "attribute": "reachLength", "value": "3.3", "unit": "km", "evidence": "R-SOUTH has a reach length of 3.3 km."}],
            "ontology_updates": [],
        }
        draft = ingestion.create_draft(
            self.data, title="South record", source_filename="south.txt", document_type="Operational record",
            text=text, llm_proposal=json.dumps(proposal), llm_provider="test",
        )
        self.assertEqual(draft["validation"]["aligned_ontology_version"], self.data["ontology_catalog"]["version"])
        self.assertEqual(draft["evolution_protocol"]["phase"], "quarantined_proposal")
        self.assertEqual(next(x for x in draft["ontology_candidates"] if x["label"] == "F-22")["suggested_class"], "Facility")
        # Facility is not currently a SpatialEntity.  The system must surface
        # that signature mismatch instead of silently publishing it.
        invalid = next(x for x in draft["relation_candidates"] if x["subject"] == "F-22")
        self.assertEqual(invalid["validation"]["status"], "needs_ontology_update")
        valid_entities = [x["candidate_id"] for x in draft["ontology_candidates"] if x["validation"]["status"] == "validated"]
        valid_relations = [x["candidate_id"] for x in draft["relation_candidates"] if x["validation"]["status"] == "validated"]
        valid_attributes = [x["candidate_id"] for x in draft["attribute_candidates"] if x["validation"]["status"] == "validated"]
        publication = ingestion.publish_draft(self.data_path, draft["draft_id"], entity_ids=valid_entities,
                                              relation_ids=valid_relations, attribute_ids=valid_attributes,
                                              ontology_update_ids=[])
        published = json.loads(self.data_path.read_text(encoding="utf-8"))
        self.assertEqual(publication["published_relation_count"], 2)
        self.assertEqual(publication["published_attribute_count"], 1)
        self.assertEqual(publication["ontology_evolution"]["base_ontology_version"], self.data["ontology_catalog"]["version"])
        self.assertEqual(publication["ontology_evolution"]["published_schema_delta"], [])
        self.assertEqual(next(x for x in published["entities"] if x["label"] == "F-22")["properties"][0]["class"], "Facility")
        self.assertTrue(any(x["subject"] == "R-SOUTH" and x["predicate"] == "reachLength" and x["object"] == "3.3" for x in published["triple_records"]))

    def test_candidate_scope_follows_two_hop_spatial_graph_not_source_class(self):
        data, _ = uniview._load()
        labels = uniview._spatial_scope_labels(data, ["S-BEC"])
        self.assertIn("S-BEC", labels)
        self.assertIn("R-BEC", labels)
        self.assertIn("R-BEC", labels)  # RiverReach is not a legacy source type.
        self.assertEqual(uniview._contract_source_candidates(data, {"target_entities": ["S-BEC"]}, {}), labels)

    def test_natural_downstream_wording_is_normalized_to_registered_relations(self):
        text = (
            "R-SOUTH runs through the southern ecological buffer zone. "
            "The F-22 overflow outlet sits 0.9 km downstream of S-SOUTH on R-SOUTH."
        )
        entities = ingestion._candidate_entities(self.data, text)
        relations = ingestion._candidate_relations(self.data, text, entities)
        classes = {row["label"]: row["suggested_class"] for row in entities}
        self.assertEqual(classes["S-SOUTH"], "MonitoringStation")
        self.assertEqual(classes["F-22"], "DischargeOutlet")
        triples = {(row["subject"], row["predicate"], row["object"]) for row in relations}
        self.assertIn(("S-SOUTH", "upstreamOf", "F-22"), triples)
        self.assertIn(("F-22", "locatedOn", "R-SOUTH"), triples)


if __name__ == "__main__":
    unittest.main()
