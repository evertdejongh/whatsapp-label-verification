import { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import Table from 'react-bootstrap/Table';
import Form from 'react-bootstrap/Form';
import Button from 'react-bootstrap/Button';
import Badge from 'react-bootstrap/Badge';
import Modal from 'react-bootstrap/Modal';
import { toast } from 'react-toastify';
import { PageHeading } from '../../Shared/components/PageHeading';
import { SortableTh } from '../../Shared/components/SortableTh';
import { useSort } from '../../Shared/hooks/useSort';
import { naturalCompare } from '../../Shared/utils/naturalCompare';
import { usersApi, type IGrowerUser } from '../api/usersApi';
import { groupsApi } from '../../Groups/api/groupsApi';

type SortField = 'email' | 'display_name' | 'phone' | 'role' | 'status';

export function GrowersListing() {
  const queryClient = useQueryClient();
  const { data: growers } = useQuery({ queryKey: ['users'], queryFn: usersApi.list });
  const { data: groups } = useQuery({ queryKey: ['groups'], queryFn: groupsApi.list });
  const [showCreate, setShowCreate] = useState(false);
  const [editing, setEditing] = useState<IGrowerUser | null>(null);
  const { sortField, sortDir, toggleSort } = useSort<SortField>('email');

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

  const openEdit = (u: IGrowerUser) => {
    setEditing(u);
    setDisplayName(u.display_name ?? '');
    setPhone(u.phone ?? '');
    setAgentCode(u.agent_code ?? '');
    setRole(u.role);
    setGroupIds(u.group_ids ?? []);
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

  const activateMutation = useMutation({
    mutationFn: (id: string) => usersApi.update(id, { status: 'active' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['users'] });
      toast.success('Account activated');
    },
  });

  const updateMutation = useMutation({
    mutationFn: () =>
      usersApi.update(editing!.user_id, {
        display_name: displayName,
        phone,
        agent_code: agentCode,
        role,
        group_ids: groupIds,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['users'] });
      toast.success('Grower updated');
      setEditing(null);
      resetForm();
    },
    onError: (err: unknown) => toast.error((err as Error).message || 'Could not update grower'),
  });

  const resendInviteMutation = useMutation({
    mutationFn: (id: string) => usersApi.resendInvite(id),
    onSuccess: () => toast.success('Invite email resent'),
    onError: () => toast.error('Could not resend invite -- the grower may have already signed in'),
  });

  const toggleGroup = (id: string) => {
    setGroupIds((prev) => (prev.includes(id) ? prev.filter((g) => g !== id) : [...prev, id]));
  };

  const groupName = (id: string) => groups?.find((g) => g.group_id === id)?.name ?? id;

  const sortedGrowers = [...(growers ?? [])].sort((a, b) => {
    const dir = sortDir === 'asc' ? 1 : -1;
    return naturalCompare(String(a[sortField] ?? ''), String(b[sortField] ?? '')) * dir;
  });

  return (
    <div>
      <PageHeading title="Manage Growers">
        <Button onClick={() => setShowCreate(true)}>Add grower</Button>
      </PageHeading>

      <Table responsive hover>
        <thead>
          <tr>
            <SortableTh field="email" label="Email" sortField={sortField} sortDir={sortDir} onSort={toggleSort} />
            <SortableTh field="display_name" label="Name" sortField={sortField} sortDir={sortDir} onSort={toggleSort} />
            <SortableTh field="phone" label="Phone" sortField={sortField} sortDir={sortDir} onSort={toggleSort} />
            <SortableTh field="role" label="Role" sortField={sortField} sortDir={sortDir} onSort={toggleSort} />
            <th>Groups</th>
            <SortableTh field="status" label="Status" sortField={sortField} sortDir={sortDir} onSort={toggleSort} />
            <th></th>
          </tr>
        </thead>
        <tbody>
          {sortedGrowers.map((u) => (
            <tr key={u.user_id}>
              <td>{u.email}</td>
              <td>{u.display_name}</td>
              <td>{u.phone}</td>
              <td>{u.role}</td>
              <td>{u.group_ids?.map((g) => <Badge bg="secondary" className="me-1" key={g}>{groupName(g)}</Badge>)}</td>
              <td>{u.status}</td>
              <td className="d-flex gap-2">
                <Button size="sm" variant="outline-secondary" onClick={() => openEdit(u)}>
                  Edit
                </Button>
                <Button
                  size="sm"
                  variant="outline-secondary"
                  disabled={resendInviteMutation.isPending}
                  onClick={() => resendInviteMutation.mutate(u.user_id)}
                >
                  Resend invite
                </Button>
                {u.status === 'active' ? (
                  <Button size="sm" variant="outline-danger" onClick={() => deactivateMutation.mutate(u.user_id)}>
                    Deactivate
                  </Button>
                ) : (
                  <Button size="sm" variant="outline-success" onClick={() => activateMutation.mutate(u.user_id)}>
                    Activate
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

      <Modal show={!!editing} onHide={() => { setEditing(null); resetForm(); }}>
        <Modal.Header closeButton><Modal.Title>Edit grower</Modal.Title></Modal.Header>
        <Form
          onSubmit={(e) => {
            e.preventDefault();
            updateMutation.mutate();
          }}
        >
          <Modal.Body>
            <Form.Group className="mb-3">
              <Form.Label>Email</Form.Label>
              <Form.Control value={editing?.email ?? ''} disabled />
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
            <Button variant="secondary" onClick={() => { setEditing(null); resetForm(); }}>Cancel</Button>
            <Button type="submit" disabled={updateMutation.isPending}>Save</Button>
          </Modal.Footer>
        </Form>
      </Modal>
    </div>
  );
}
