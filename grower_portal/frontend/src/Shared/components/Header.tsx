import Navbar from 'react-bootstrap/Navbar';
import Nav from 'react-bootstrap/Nav';
import NavDropdown from 'react-bootstrap/NavDropdown';
import { Link } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';

export function Header() {
  const { user, logout } = useAuth();

  return (
    <Navbar bg="dark" variant="dark" expand="lg" className="px-3">
      <Navbar.Brand as={Link} to="/feed">Dole Grower Portal</Navbar.Brand>
      <Navbar.Toggle aria-controls="main-nav" />
      <Navbar.Collapse id="main-nav">
        <Nav className="me-auto">
          <Nav.Link as={Link} to="/feed">Feed</Nav.Link>
          <Nav.Link as={Link} to="/calendar">Calendar</Nav.Link>
          <Nav.Link as={Link} to="/documents">Documents</Nav.Link>
          <Nav.Link as={Link} to="/messages">Messages</Nav.Link>
          {user?.isAdmin && (
            <NavDropdown title="Admin" id="admin-nav-dropdown">
              <NavDropdown.Item as={Link} to="/admin/compose">Compose</NavDropdown.Item>
              <NavDropdown.Item as={Link} to="/admin/groups">Manage Groups</NavDropdown.Item>
              <NavDropdown.Item as={Link} to="/admin/categories">Manage Categories</NavDropdown.Item>
              <NavDropdown.Item as={Link} to="/admin/growers">Manage Growers</NavDropdown.Item>
            </NavDropdown>
          )}
        </Nav>
        <Nav>
          <Navbar.Text className="me-3">{user?.email}</Navbar.Text>
          <Nav.Link onClick={logout}>Log out</Nav.Link>
        </Nav>
      </Navbar.Collapse>
    </Navbar>
  );
}
