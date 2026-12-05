Local environment (HDR) asset root (Phase 9.1).

Files load ONLY from the local asset roots, same-origin, and ONLY when listed
in acs_pbr.json -> texture_policy.local_texture_sets. No environment file is
shipped: this directory holds this note only, and the renderer builds its
environment in code. No CDN. No remote host. Adding a file here without
declaring it in the specification does nothing by design.
(The photographed surfaces of the visitor's view are in ../materials/.)
