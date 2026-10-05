# Prompt 170 Platform Administration Boundaries

Platform administrative actions use `admin_user`/`super_admin_user`, backed by `User.is_admin`. Agency operations use account type plus active agency membership. Direct tests cover ordinary-user denial for admin routes and protected agency actions.

The code does not persist a distinct Super Admin role, and the boolean admin model does not provide fine-grained platform permissions. This is documented behavior; no privilege expansion was introduced.
