import { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import Spinner from 'react-bootstrap/Spinner';
import Table from 'react-bootstrap/Table';
import Button from 'react-bootstrap/Button';
import Badge from 'react-bootstrap/Badge';
import Modal from 'react-bootstrap/Modal';
import Form from 'react-bootstrap/Form';
import Row from 'react-bootstrap/Row';
import Col from 'react-bootstrap/Col';
import { toast } from 'react-toastify';
import { PageHeading } from '../../Shared/components/PageHeading';
import { useAuth } from '../../Shared/context/AuthContext';
import { TargetPicker } from '../../Admin/components/TargetPicker';
import { eventsApi, type IEvent } from '../api/eventsApi';
import { groupsApi } from '../../Groups/api/groupsApi';

export function Calendar() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const { data: events, isLoading } = useQuery({ queryKey: ['events'], queryFn: eventsApi.list });
  const { data: groups } = useQuery({ queryKey: ['groups'], queryFn: groupsApi.list });
  const sorted = [...(events ?? [])].sort((a, b) => a.start.localeCompare(b.start));

  const [editing, setEditing] = useState<IEvent | null>(null);
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [start, setStart] = useState('');
  const [end, setEnd] = useState('');
  const [location, setLocation] = useState('');
  const [target, setTarget] = useState<'all' | string[]>('all');

  const removeMutation = useMutation({
    mutationFn: (id: string) => eventsApi.remove(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['events'] });
      toast.success('Event deleted');
    },
    onError: () => toast.error('Could not delete event'),
  });

  const updateMutation = useMutation({
    mutationFn: () => eventsApi.update(editing!.event_id, { title, description, start, end, location, target }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['events'] });
      toast.success('Event updated');
      setEditing(null);
    },
    onError: () => toast.error('Could not update event'),
  });

  const openEdit = (event: IEvent) => {
    setEditing(event);
    setTitle(event.title);
    setDescription(event.description);
    setStart(event.start);
    setEnd(event.end);
    setLocation(event.location);
    setTarget(event.target === 'all' ? 'all' : (Array.isArray(event.target) ? event.target : [event.target]));
  };

  const audienceLabel = (eventTarget: string | string[]) => {
    if (eventTarget === 'all') return <Badge bg="secondary">All growers</Badge>;
    const ids = Array.isArray(eventTarget) ? eventTarget : [eventTarget];
    return ids.map((id) => (
      <Badge bg="secondary" className="me-1" key={id}>
        {groups?.find((g) => g.group_id === id)?.name ?? id}
      </Badge>
    ));
  };

  return (
    <div>
      <PageHeading title="Calendar" />
      {isLoading && <Spinner animation="border" size="sm" />}
      {!isLoading && sorted.length === 0 && <p className="text-muted">No upcoming events.</p>}
      {sorted.length > 0 && (
        <Table responsive hover>
          <thead>
            <tr>
              <th>When</th>
              <th>Title</th>
              <th>Location</th>
              <th>Description</th>
              {user?.isAdmin && <th>Audience</th>}
              <th></th>
            </tr>
          </thead>
          <tbody>
            {sorted.map((event) => (
              <tr key={event.event_id}>
                <td style={{ whiteSpace: 'nowrap' }}>
                  {new Date(event.start).toLocaleString()}
                  {event.end && <> &ndash; {new Date(event.end).toLocaleString()}</>}
                </td>
                <td>{event.title}</td>
                <td>{event.location}</td>
                <td>{event.description}</td>
                {user?.isAdmin && <td>{audienceLabel(event.target)}</td>}
                <td className="d-flex gap-2">
                  {user?.isAdmin && (
                    <>
                      <Button size="sm" variant="outline-secondary" onClick={() => openEdit(event)}>
                        Edit
                      </Button>
                      <Button size="sm" variant="outline-danger" onClick={() => removeMutation.mutate(event.event_id)}>
                        Delete
                      </Button>
                    </>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </Table>
      )}

      <Modal show={!!editing} onHide={() => setEditing(null)}>
        <Modal.Header closeButton><Modal.Title>Edit event</Modal.Title></Modal.Header>
        <Form
          onSubmit={(e) => {
            e.preventDefault();
            updateMutation.mutate();
          }}
        >
          <Modal.Body>
            <Form.Group className="mb-3">
              <Form.Label>Title</Form.Label>
              <Form.Control value={title} onChange={(e) => setTitle(e.target.value)} required />
            </Form.Group>
            <Row>
              <Col>
                <Form.Group className="mb-3">
                  <Form.Label>Starts</Form.Label>
                  <Form.Control type="datetime-local" value={start} onChange={(e) => setStart(e.target.value)} required />
                </Form.Group>
              </Col>
              <Col>
                <Form.Group className="mb-3">
                  <Form.Label>Ends</Form.Label>
                  <Form.Control type="datetime-local" value={end} onChange={(e) => setEnd(e.target.value)} />
                </Form.Group>
              </Col>
            </Row>
            <Form.Group className="mb-3">
              <Form.Label>Location</Form.Label>
              <Form.Control value={location} onChange={(e) => setLocation(e.target.value)} />
            </Form.Group>
            <Form.Group className="mb-3">
              <Form.Label>Description</Form.Label>
              <Form.Control as="textarea" rows={3} value={description} onChange={(e) => setDescription(e.target.value)} />
            </Form.Group>
            <TargetPicker value={target} onChange={setTarget} />
          </Modal.Body>
          <Modal.Footer>
            <Button variant="secondary" onClick={() => setEditing(null)}>Cancel</Button>
            <Button type="submit" disabled={updateMutation.isPending}>Save</Button>
          </Modal.Footer>
        </Form>
      </Modal>
    </div>
  );
}
