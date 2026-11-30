import unittest

from src.validation import derive_zone_name
from src.validation import positive_int
from src.validation import validate_db_instance_class
from src.validation import validate_hostname
from src.validation import validate_log_retention
from src.validation import validate_task_size
from src.validation import validate_generation


class ValidationTests(unittest.TestCase):
    def test_original_data_identities_are_default(self):
        self.assertEqual(validate_generation(None), "")
        self.assertEqual(validate_generation(""), "")

    def test_explicit_reset_generation_is_valid(self):
        self.assertEqual(validate_generation("b116b0b2-f5c7-4725-a8e3-ab2b9360b837"),
                         "b116b0b2-f5c7-4725-a8e3-ab2b9360b837")

    def test_invalid_reset_identifiers_fail_before_provisioning(self):
        for value in ("../data", "AOC", "x" * 41, "data name"):
            with self.assertRaises(ValueError):
                validate_generation(value)

    def test_accepts_valid_hostname(self) -> None:
        self.assertEqual(validate_hostname("paperclip.tritsch.org"), "paperclip.tritsch.org")

    def test_rejects_invalid_hostnames(self) -> None:
        for value in ("", "-bad.tritsch.org", "paperclip..org", "paper clip.tritsch.org"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_hostname(value)

    def test_derives_zone_name(self) -> None:
        self.assertEqual(derive_zone_name("paperclip.tritsch.org"), "tritsch.org")
        self.assertEqual(derive_zone_name("a.b.tritsch.email"), "tritsch.email")

    def test_derive_zone_name_requires_subdomain(self) -> None:
        with self.assertRaises(ValueError):
            derive_zone_name("tritsch.org")

    def test_validates_fargate_task_sizes(self) -> None:
        self.assertEqual(validate_task_size("1024", "2048"), ("1024", "2048"))
        self.assertEqual(validate_task_size("256", "512"), ("256", "512"))

    def test_eight_cpu_controller_memory_boundaries(self) -> None:
        for memory in ("16384", "20480", "61440"):
            self.assertEqual(validate_task_size("8192", memory), ("8192", memory))
        for memory in ("8192", "17408", "65536"):
            with self.assertRaises(ValueError):
                validate_task_size("8192", memory)

    def test_rejects_invalid_fargate_task_sizes(self) -> None:
        with self.assertRaises(ValueError):
            validate_task_size("999", "2048")
        with self.assertRaises(ValueError):
            validate_task_size("256", "4096")

    def test_validates_db_instance_class(self) -> None:
        self.assertEqual(validate_db_instance_class("db.t4g.micro"), "db.t4g.micro")
        with self.assertRaises(ValueError):
            validate_db_instance_class("t4g.micro")

    def test_validates_log_retention(self) -> None:
        self.assertEqual(validate_log_retention(30), 30)
        with self.assertRaises(ValueError):
            validate_log_retention(31)

    def test_positive_int(self) -> None:
        self.assertEqual(positive_int("size", 20, 20), 20)
        with self.assertRaises(ValueError):
            positive_int("size", 19, 20)


if __name__ == "__main__":
    unittest.main()
