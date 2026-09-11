import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import get_current_active_user, get_password_hash, verify_password
from app.database import Base, get_db
from app.models import OperationLog, User, UserRole
from app.routers.users import router


class UserPasswordResetTest(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            'sqlite://',
            connect_args={'check_same_thread': False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(bind=self.engine)()
        self.admin = User(
            username='admin', real_name='管理员', role=UserRole.ADMIN.value,
            hashed_password=get_password_hash('old-password'), is_active=True,
        )
        self.target = User(
            username='Student001', real_name='学生', role=UserRole.STUDENT.value,
            hashed_password=get_password_hash('old-password'), is_active=True,
        )
        self.db.add_all([self.admin, self.target])
        self.db.commit()
        self.actor = self.admin
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_db] = lambda: self.db
        app.dependency_overrides[get_current_active_user] = lambda: self.actor
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        self.db.close()
        self.engine.dispose()

    def test_admin_reset_persists_username_password_and_audit_log(self):
        admin_hash = self.admin.hashed_password
        response = self.client.post(f'/api/users/{self.target.id}/reset-password')
        self.assertEqual(response.status_code, 200)
        self.db.expire_all()
        self.assertTrue(verify_password('Student001', self.target.hashed_password))
        self.assertFalse(verify_password('old-password', self.target.hashed_password))
        self.assertNotEqual(self.target.hashed_password, self.target.username)
        self.assertEqual(self.admin.hashed_password, admin_hash)
        self.assertEqual(self.target.real_name, '学生')
        self.assertEqual(self.target.role, UserRole.STUDENT.value)
        self.assertTrue(self.target.is_active)
        log = self.db.query(OperationLog).one()
        self.assertEqual(log.user_id, self.admin.id)
        self.assertEqual(log.target_id, self.target.id)
        self.assertIn('重置密码', log.details)
        self.assertNotIn('hashed_password', response.text)

    def test_non_admin_roles_cannot_reset_even_their_own_password(self):
        original_hash = self.target.hashed_password
        for role in (UserRole.TEACHER, UserRole.CLASS_TEACHER, UserRole.STUDENT):
            with self.subTest(role=role):
                self.target.role = role.value
                self.db.commit()
                self.actor = self.target
                response = self.client.post(f'/api/users/{self.target.id}/reset-password')
                self.assertEqual(response.status_code, 403)
                self.assertEqual(self.target.hashed_password, original_hash)
        self.assertEqual(self.db.query(OperationLog).count(), 0)

    def test_missing_user_returns_404(self):
        response = self.client.post('/api/users/99999/reset-password')
        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.db.query(OperationLog).count(), 0)

    def test_admin_can_reset_own_password(self):
        response = self.client.post(f'/api/users/{self.admin.id}/reset-password')
        self.assertEqual(response.status_code, 200)
        self.db.expire_all()
        self.assertTrue(verify_password(self.admin.username, self.admin.hashed_password))


if __name__ == '__main__':
    unittest.main()
