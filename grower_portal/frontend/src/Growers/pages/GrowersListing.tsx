import { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import Table from 'react-bootstrap/Table';
import Form from 'react-bootstrap/Form';
import Button from 'react-bootstrap/Button';
import Badge from 'react-bootstrap/Badge';
import Modal from 'react-bootstrap/Modal';
import { toast } from 'react-toastify';
import { PageHeading } from '../../Shared/components/PageHeading';
import { usersApi } from '../api/usersApi';
import { groupsApi } from '../../Groups/api/groupsApi';

export function GrowersListing() {
  const queryClient = useQueryClient();
  const { data: growers } = useQuery({ queryKey: ['users'], queryFn: usersApi.list });
  const { data: groups } = useQuery({ queryKey: ['groups'], queryFn: groupsApi.list });
  const [showCreate, setShowCreate] = useState(false);

  const [email, setEmail] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [phone, setPhone] = useState('');
  const [agentCode, setAgentCode] = useState('');
  const [role, setRole] = useState<'grower' | 'admin'>('grower');
  const [groupIds, setGroupIds] = useState<string[]>([]);

  const resetForm = () => {
    setEmail('');
    setDisplayName('');
    setPhone('');
    setAgentCode('');
    setRole('grower');
    setGroupIds([]);
  };

  const createMutation = useMutation({
    mutationFn: () => usersApi.create({ email, display_name: displayName, phone, agent_code: agentCode, role, group_ids: groupIds }),
    onSuccess: () => {
      resetForm();
      setShowCreate(false);
      queryClient.invalidateQueries({ queryKey: ['users'] });
      toast.success('Grower account created -- an invite email has been sent');
    },
    onError: (err: unknown) => toast.error((err as Error).message || 'Could not create account'),
  });

  const deactivateMutation = useMutation({
    mutationFn: (id: string) => usersApi.deactivate(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['users'] });
      toast.success('Account deactivated');
    },
  });

  const toggleGroup = (id: string) => {
    setGroupIds((prev) => (prev.includes(id) ? prev.filter((g) => g !== id) : [...prev, id]));
  };

  const groupName = (id: string) => groups?.find((g) => g.group_id === id)?.name ?? id;

  return (
    <div>
      <PageHeading title="Manage Growers">
        <Button onClick={() => setShowCreate(true)}>Add grower</Button>
      </PageHeading>

      <Table responsive hover>
        <thead>
          <tr>
            <th>Email</th>
            <th>Name</th>
            <th>Phone</th>
            <th>Role</th>
            <th>Groups</th>
            <th>Status</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {growers?.map((u) => (
            <tr key={u.user_id}>
              <td>{u.email}</td>
              <td>{u.display_name}</td>
              <td>{u.phone}</td>
              <td>{u.role}</td>
              <td>{u.group_ids?.map((g) => <Badge bg="secondary" className="me-1" key={g}>{groupName(g)}</Badge>)}</td>
              <td>{u.status}</td>
              <td>
                {u.status === 'active' && (
                  <Button size="sm" variant="outline-danger" onClick={() => deactivateMutation.mutate(u.user_id)}>
                    Deactivate
                  </Button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </Table>

      <Modal show={showCreate} onHide={() => setShowCreate(false)}>
        <Modal.Header closeButton><Modal.Title>Add grower</Modal.Title></Modal.Header>
        <Form
          onSubmit={(e) => {
            e.preventDefault();
            createMutation.mutate();
          }}
        >
          <Modal.Body>
            <Form.Group className="mb-3">
              <Form.Label>Email</Form.Label>
              <Form.Control type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
            </Form.Group>
            <Form.Group className="mb-3">
              <Form.Label>Display name</Form.Label>
              <Form.Control value={displayName} onChange={(e) => setDisplayName(e.target.value)} />
            </Form.Group>
            <Form.Group className="mb-3">
              <Form.Label>WhatsApp phone number</Form.Label>
              <Form.Control placeholder="e.g. 27821234567" value={phone} onChange={(e) => setPhone(e.target.value)} />
            </Form.Group>
            <Form.Group className="mb-3">
              <Form.Label>Agent/importer code (optional)</Form.Label>
              <Form.Control value={agentCode} onChange={(e) => setAgentCode(e.target.value)} />
            </Form.Group>
            <Form.Group className="mb-3">
              <Form.Label>Role</Form.Label>
              <Form.Select value={role} onChange={(e) => setRole(e.target.value as 'grower' | 'admin')}>
                <option value="grower">Grower</option>
                <option value="admin">Admin</option>
              </Form.Select>
            </Form.Group>
            <Form.Group className="mb-3">
              <Form.Label>Groups</Form.Label>
              {groups?.map((g) => (
                <Form.Check
                  key={g.group_id}
                  type="checkbox"
                  label={g.name}
                  checked={groupIds.includes(g.group_id)}
                  onChange={() => toggleGroup(g.group_id)}
                />
              ))}
            </Form.Group>
          </Modal.Body>
          <Modal.Footer>
            <Button variant="secondary" onClick={() => setShowCreate(false)}>Cancel</Button>
            <Button type="submit" disabled={createMutation.isPending}>Create</Button>
          </Modal.Footer>
        </Form>
      </Modal>
    </div>
  );
}
