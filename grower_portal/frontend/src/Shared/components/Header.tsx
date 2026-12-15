import { useState } from 'react';
import Navbar from 'react-bootstrap/Navbar';
import Nav from 'react-bootstrap/Nav';
import NavDropdown from 'react-bootstrap/NavDropdown';
import { Link } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';

export function Header() {
  const { user, logout } = useAuth();
  const [expanded, setExpanded] = useState(false);
  const close = () => setExpanded(false);

  return (
    <Navbar bg="dark" variant="dark" expand="lg" className="px-3" expanded={expanded} onToggle={setExpanded}>
      <Navbar.Brand as={Link} to="/documents" onClick={close}>Dole Grower Portal</Navbar.Brand>
      <Navbar.Toggle aria-controls="main-nav" />
      <Navbar.Collapse id="main-nav">
        <Nav className="me-auto">
          <Nav.Link as={Link} to="/feed" onClick={close}>Feed</Nav.Link>
          <Nav.Link as={Link} to="/calendar" onClick={close}>Calendar</Nav.Link>
          <Nav.Link as={Link} to="/documents" onClick={close}>Documents</Nav.Link>
          <Nav.Link as={Link} to="/messages" onClick={close}>Messages</Nav.Link>
          {user?.isAdmin && (
            <NavDropdown title="Admin" id="admin-nav-dropdown">
              <NavDropdown.Item as={Link} to="/admin/compose" onClick={close}>Compose</NavDropdown.Item>
              <NavDropdown.Item as={Link} to="/admin/groups" onClick={close}>Manage Groups</NavDropdown.Item>
              <NavDropdown.Item as={Link} to="/admin/categories" onClick={close}>Manage Categories</NavDropdown.Item>
              <NavDropdown.Item as={Link} to="/admin/growers" onClick={close}>Manage Growers</NavDropdown.Item>
            </NavDropdown>
          )}
        </Nav>
        <Nav>
          <Navbar.Text className="me-3">{user?.email}</Navbar.Text>
          <Nav.Link onClick={() => { close(); logout(); }}>Log out</Nav.Link>
        </Nav>
      </Navbar.Collapse>
    </Navbar>
  );
}
