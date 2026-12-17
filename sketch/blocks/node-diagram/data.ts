// A sample tree. Replace it with yours: an org chart, an approval chain, a sitemap.
// `meta` is the one gray line under the name; `icon` (a lucide class) replaces the face.
export const root = {
  id: 'ceo', name: 'Ines Duarte', meta: 'Chief executive', children: [
    { id: 'ops', name: 'Kofi Mensah', meta: 'Operations', children: [
      { id: 'w1', name: 'Lea Novak', meta: 'Warehouse lead' },
      { id: 'w2', name: 'Omar Haddad', meta: 'Logistics' },
      { id: 'w3', name: 'Sara Lind', meta: 'Fleet' },
    ] },
    { id: 'eng', name: 'Ravi Iyer', meta: 'Engineering', children: [
      { id: 'e1', name: 'Mia Torres', meta: 'Platform', children: [{ id: 'e11', name: 'Jon Park', meta: 'Engineer' }] },
      { id: 'e2', name: 'Noah Klein', meta: 'Mobile' },
    ] },
    { id: 'fin', name: 'Aiko Sato', meta: 'Finance' },
  ],
}
