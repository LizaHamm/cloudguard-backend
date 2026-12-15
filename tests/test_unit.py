import os
import unittest
from pydantic import ValidationError
from app.schemas import CreateIncident,UpdateIncident
from app.security import hash_password,verify_password,issue_token,read_token
class UnitTests(unittest.TestCase):
    def test_password(self):
        h=hash_password("Example-test-1234")
        self.assertTrue(verify_password("Example-test-1234",h))
        self.assertFalse(verify_password("wrong",h))
        self.assertNotEqual(h,hash_password("Example-test-1234"))
    def test_token(self):
        os.environ["JWT_SECRET"]="a"*64
        self.assertEqual(read_token(issue_token(42)),42)
    def test_blank_title(self):
        with self.assertRaises(ValidationError):
            CreateIncident(title=" ",description="test",priority="LOW",service_id=1)
    def test_invalid_priority(self):
        with self.assertRaises(ValidationError):
            CreateIncident(title="test",description="test",priority="URGENT",service_id=1)
    def test_invalid_patch(self):
        with self.assertRaises(ValidationError):
            UpdateIncident(status=None)
        with self.assertRaises(ValidationError):
            UpdateIncident()
    def test_explicit_unassign(self):
        self.assertEqual(UpdateIncident(assigned_to=None).model_dump(exclude_unset=True),{"assigned_to":None})
if __name__=="__main__":
    unittest.main()
