import { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import Tabs from 'react-bootstrap/Tabs';
import Tab from 'react-bootstrap/Tab';
import Form from 'react-bootstrap/Form';
import Button from 'react-bootstrap/Button';
import Row from 'react-bootstrap/Row';
import Col from 'react-bootstrap/Col';
import { toast } from 'react-toastify';
import { PageHeading } from '../../Shared/components/PageHeading';
import { TargetPicker } from '../components/TargetPicker';
import { postsApi } from '../../Feed/api/postsApi';
import { eventsApi } from '../../Calendar/api/eventsApi';
import { documentsApi, UNCATEGORIZED } from '../../Documents/api/documentsApi';

function broadcastToast(result?: { sent: number; failed: number; recipients: number; error?: string }) {
  if (!result) return;
  if (result.error) {
    toast.warning(`Saved, but broadcast was skipped: ${result.error}`);
  } else {
    toast.success(`Broadcast sent to ${result.sent} of ${result.recipients} growers`);
  }
}

function PostForm() {
  const queryClient = useQueryClient();
  const [title, setTitle] = useState('');
  const [body, setBody] = useState('');
  const [target, setTarget] = useState<'all' | string[]>('all');
  const [broadcast, setBroadcast] = useState(true);

  const mutation = useMutation({
    mutationFn: () => postsApi.create({ title, body, target, broadcast }),
    onSuccess: (post) => {
      setTitle('');
      setBody('');
      queryClient.invalidateQueries({ queryKey: ['posts'] });
      toast.success('Announcement published');
      broadcastToast(post.broadcast_result);
    },
    onError: () => toast.error('Could not publish announcement'),
  });

  return (
    <Form
      className="mt-3"
      onSubmit={(e) => {
        e.preventDefault();
        if (title.trim() && body.trim()) mutation.mutate();
      }}
    >
      <Form.Group className="mb-3">
        <Form.Label>Title</Form.Label>
        <Form.Control value={title} onChange={(e) => setTitle(e.target.value)} required />
      </Form.Group>
      <Form.Group className="mb-3">
        <Form.Label>Message</Form.Label>
        <Form.Control as="textarea" rows={4} value={body} onChange={(e) => setBody(e.target.value)} required />
      </Form.Group>
      <TargetPicker value={target} onChange={setTarget} />
      <Form.Check
        className="mb-3"
        type="checkbox"
        label="Also send as a WhatsApp message to recipients"
        checked={broadcast}
        onChange={(e) => setBroadcast(e.target.checked)}
      />
      <Button type="submit" disabled={mutation.isPending}>Publish announcement</Button>
    </Form>
  );
}

function EventForm() {
  const queryClient = useQueryClient();
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [start, setStart] = useState('');
  const [end, setEnd] = useState('');
  const [location, setLocation] = useState('');
  const [target, setTarget] = useState<'all' | string[]>('all');
  const [broadcast, setBroadcast] = useState(true);

  const mutation = useMutation({
    mutationFn: () => eventsApi.create({ title, description, start, end, location, target, broadcast }),
    onSuccess: (event) => {
      setTitle('');
      setDescription('');
      setStart('');
      setEnd('');
      setLocation('');
      queryClient.invalidateQueries({ queryKey: ['events'] });
      toast.success('Event added');
      broadcastToast(event.broadcast_result);
    },
    onError: () => toast.error('Could not add event'),
  });

  return (
    <Form
      className="mt-3"
      onSubmit={(e) => {
        e.preventDefault();
        if (title.trim() && start) mutation.mutate();
      }}
    >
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
      <Form.Check
        className="mb-3"
        type="checkbox"
        label="Also send as a WhatsApp message to recipients"
        checked={broadcast}
        onChange={(e) => setBroadcast(e.target.checked)}
      />
      <Button type="submit" disabled={mutation.isPending}>Add event</Button>
    </Form>
  );
}

function DocumentForm() {
  const queryClient = useQueryClient();
  const { data: documents } = useQuery({ queryKey: ['documents'], queryFn: documentsApi.list });
  const existingCategoryNames = useMemo(
    () => [...new Set((documents ?? []).map((d) => d.category?.trim() || UNCATEGORIZED))].sort(),
    [documents],
  );
  const [title, setTitle] = useState('');
  const [category, setCategory] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [target, setTarget] = useState<'all' | string[]>('all');
  const [broadcast, setBroadcast] = useState(true);

  const mutation = useMutation({
    mutationFn: () => documentsApi.upload(file as File, title, category, target, broadcast),
    onSuccess: (doc) => {
      setTitle('');
      setCategory('');
      setFile(null);
      queryClient.invalidateQueries({ queryKey: ['documents'] });
      toast.success('Document shared');
      broadcastToast(doc.broadcast_result);
    },
    onError: () => toast.error('Could not upload document'),
  });

  return (
    <Form
      className="mt-3"
      onSubmit={(e) => {
        e.preventDefault();
        if (title.trim() && file) mutation.mutate();
      }}
    >
      <Form.Group className="mb-3">
        <Form.Label>Title</Form.Label>
        <Form.Control value={title} onChange={(e) => setTitle(e.target.value)} required />
      </Form.Group>
      <Form.Group className="mb-3">
        <Form.Label>Category</Form.Label>
        <Form.Control
          list="compose-document-category-options"
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          placeholder={UNCATEGORIZED}
        />
        <datalist id="compose-document-category-options">
          {existingCategoryNames.map((name) => <option key={name} value={name} />)}
        </datalist>
      </Form.Group>
      <Form.Group className="mb-3">
        <Form.Label>File</Form.Label>
        <Form.Control type="file" onChange={(e) => setFile((e.target as HTMLInputElement).files?.[0] ?? null)} required />
      </Form.Group>
      <TargetPicker value={target} onChange={setTarget} />
      <Form.Check
        className="mb-3"
        type="checkbox"
        label="Also send as a WhatsApp message to recipients"
        checked={broadcast}
        onChange={(e) => setBroadcast(e.target.checked)}
      />
      <Button type="submit" disabled={mutation.isPending || !file}>Upload document</Button>
    </Form>
  );
}

export function Compose() {
  return (
    <div>
      <PageHeading title="Compose" />
      <Tabs defaultActiveKey="post" className="mb-3">
        <Tab eventKey="post" title="Announcement"><PostForm /></Tab>
        <Tab eventKey="event" title="Event"><EventForm /></Tab>
        <Tab eventKey="document" title="Document"><DocumentForm /></Tab>
      </Tabs>
    </div>
  );
}
