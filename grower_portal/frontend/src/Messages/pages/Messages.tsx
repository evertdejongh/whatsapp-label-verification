import { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import Form from 'react-bootstrap/Form';
import Button from 'react-bootstrap/Button';
import Dropdown from 'react-bootstrap/Dropdown';
import ListGroup from 'react-bootstrap/ListGroup';
import Spinner from 'react-bootstrap/Spinner';
import { PageHeading } from '../../Shared/components/PageHeading';
import { groupsApi } from '../../Groups/api/groupsApi';
import { messagesApi } from '../api/messagesApi';

export function Messages() {
  const { data: groups } = useQuery({ queryKey: ['groups'], queryFn: groupsApi.list });
  const [groupId, setGroupId] = useState<string>('');
  const [draft, setDraft] = useState('');
  const queryClient = useQueryClient();
  const activeGroupId = groupId || groups?.[0]?.group_id || '';

  const { data: messages, isLoading } = useQuery({
    queryKey: ['messages', activeGroupId],
    queryFn: () => messagesApi.list(activeGroupId),
    enabled: !!activeGroupId,
  });

  const sendMutation = useMutation({
    mutationFn: () => messagesApi.send(activeGroupId, draft),
    onSuccess: () => {
      setDraft('');
      queryClient.invalidateQueries({ queryKey: ['messages', activeGroupId] });
    },
  });

  if (groups && groups.length === 0) {
    return (
      <div>
        <PageHeading title="Messages" />
        <p className="text-muted">You're not in any group yet -- an admin needs to add you to one.</p>
      </div>
    );
  }

  return (
    <div>
      <PageHeading title="Messages" />
      <div className="d-flex align-items-center gap-2 mb-3">
        <Dropdown onSelect={(key) => key && setGroupId(key)}>
          <Dropdown.Toggle variant="outline-secondary" size="sm">Groups</Dropdown.Toggle>
          <Dropdown.Menu>
            {groups?.map((g) => (
              <Dropdown.Item key={g.group_id} eventKey={g.group_id} active={g.group_id === activeGroupId}>
                {g.name}
              </Dropdown.Item>
            ))}
          </Dropdown.Menu>
        </Dropdown>
        <span className="text-muted">{groups?.find((g) => g.group_id === activeGroupId)?.name}</span>
      </div>

      {isLoading && <Spinner animation="border" size="sm" />}

      <ListGroup className="mb-3" style={{ maxHeight: 400, overflowY: 'auto' }}>
        {messages?.map((m) => (
          <ListGroup.Item key={m.sort_key}>
            <div className="d-flex justify-content-between">
              <strong>{m.sender_email}</strong>
              <span className="text-muted" style={{ fontSize: '0.8rem' }}>{new Date(m.created_at).toLocaleString()}</span>
            </div>
            <div>{m.body}</div>
          </ListGroup.Item>
        ))}
        {messages?.length === 0 && <ListGroup.Item className="text-muted">No messages yet.</ListGroup.Item>}
      </ListGroup>

      <Form
        onSubmit={(e) => {
          e.preventDefault();
          if (draft.trim()) sendMutation.mutate();
        }}
        className="d-flex gap-2"
      >
        <Form.Control value={draft} onChange={(e) => setDraft(e.target.value)} placeholder="Write a message..." />
        <Button type="submit" disabled={!draft.trim() || sendMutation.isPending}>Send</Button>
      </Form>
    </div>
  );
}
