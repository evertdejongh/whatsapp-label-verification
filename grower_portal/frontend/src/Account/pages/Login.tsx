import { useState } from 'react';
import Form from 'react-bootstrap/Form';
import Button from 'react-bootstrap/Button';
import Alert from 'react-bootstrap/Alert';
import { useAuth } from '../../Shared/context/AuthContext';
import { login, completeNewPassword } from '../../Shared/services/CognitoAuth';

export function Login() {
  const { applySession } = useAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [needsNewPassword, setNeedsNewPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const session = await login(email, password);
      applySession(session);
    } catch (err) {
      const message = (err as Error).message;
      if (message === 'NEW_PASSWORD_REQUIRED') {
        setNeedsNewPassword(true);
      } else {
        setError(message || 'Login failed');
      }
    } finally {
      setSubmitting(false);
    }
  };

  const handleNewPassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const session = await completeNewPassword(email, password, newPassword);
      applySession(session);
    } catch (err) {
      setError((err as Error).message || 'Could not set new password');
    } finally {
      setSubmitting(false);
    }
  };

  if (needsNewPassword) {
    return (
      <Form onSubmit={handleNewPassword}>
        <p className="text-muted">This is your first login -- please choose a new password.</p>
        {error && <Alert variant="danger">{error}</Alert>}
        <Form.Group className="mb-3">
          <Form.Label>New password</Form.Label>
          <Form.Control type="password" value={newPassword} onChange={(e) => setNewPassword(e.target.value)} required minLength={10} />
        </Form.Group>
        <Button type="submit" className="w-100" disabled={submitting}>Set password &amp; log in</Button>
      </Form>
    );
  }

  return (
    <Form onSubmit={handleLogin}>
      {error && <Alert variant="danger">{error}</Alert>}
      <Form.Group className="mb-3">
        <Form.Label>Email</Form.Label>
        <Form.Control type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoFocus />
      </Form.Group>
      <Form.Group className="mb-3">
        <Form.Label>Password</Form.Label>
        <Form.Control type="password" value={password} onChange={(e) => setPassword(e.target.value)} required />
      </Form.Group>
      <Button type="submit" className="w-100" disabled={submitting}>Log in</Button>
    </Form>
  );
}
