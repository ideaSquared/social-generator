import os, shutil, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import demo_data as dd


def pet(**kw):
    d = dict(name='Biscuit', rescue='Paws Rescue', staff='staff@example.dev', type='dog', gender='male')
    d.update(kw)
    return d


class FakeApi:
    """Stands in for the app: remembers every call and answers from a small in-memory list of animals."""

    def __init__(self, base):
        self.calls, self.pets = [], FakeApi.existing

    def login(self, email, password):
        return self

    def request(self, method, path, body=None):
        FakeApi.log.append((method, path.split('?')[0], body))
        if path.startswith('/api/v1/rescues'):
            return {'data': [{'name': 'Paws Rescue', 'rescue_id': 'r1'}]}
        if method == 'GET':
            return {'data': list(self.pets)}
        if method == 'POST' and path == '/api/v1/pets':
            return {'data': {**body, 'pet_id': 'new'}}
        return {}


class DemoDataTests(unittest.TestCase):
    def setUp(self):
        FakeApi.log, FakeApi.existing = [], []
        self.photos = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.photos, True)

    def seed(self, pets):
        return dd.seed(pets, 'http://localhost:4000', self.photos, 'pw', log=lambda _: None,
                       fetch=lambda url: b'jpeg', session=FakeApi)

    def test_photo_name(self):
        self.assertEqual(dd.photo_name("Mr. Whiskers O'Malley"), 'mr-whiskers-o-malley.jpg')

    def test_validate(self):
        self.assertEqual(len(dd.validate({'pets': [pet()]})), 1)
        for bad in ({}, {'pets': []}, {'pets': [pet(staff='')]}, {'pets': [pet(), pet()]},
                    {'pets': [pet(photo='http://insecure/x.jpg')]}):
            with self.assertRaises(dd.ApiError):
                dd.validate(bad)

    def test_create_body_only_when_the_file_describes_the_animal(self):
        self.assertIsNone(dd.create_body({'name': 'Buddy', 'rescue': 'x', 'staff': 'y'}, 'r1'))
        self.assertEqual(dd.create_body(pet(), 'r1'), {'name': 'Biscuit', 'type': 'dog', 'gender': 'male', 'rescue_id': 'r1'})

    def test_creates_a_new_animal_and_points_its_photo_at_the_served_path(self):
        made = self.seed([pet(photo='https://example.com/a.jpg')])
        self.assertEqual(made, 1)
        self.assertTrue(os.path.exists(os.path.join(self.photos, 'biscuit.jpg')))
        self.assertIn(('POST', '/api/v1/pets/new/images', {'images': ['/uploads/demo/biscuit.jpg']}), FakeApi.log)

    def test_running_again_changes_nothing(self):
        FakeApi.existing = [{'name': 'Biscuit', 'pet_id': 'p1', 'images': [{'url': '/uploads/demo/biscuit.jpg'}]}]
        made = self.seed([pet(photo='https://example.com/a.jpg')])
        self.assertEqual(made, 0)
        self.assertEqual([c for c in FakeApi.log if c[0] != 'GET'], [])

    def test_an_unknown_animal_with_no_details_is_an_error(self):
        with self.assertRaises(dd.ApiError):
            self.seed([{'name': 'Ghost', 'rescue': 'Paws Rescue', 'staff': 's@example.dev'}])

    def test_refuses_anything_but_this_machine(self):
        self.assertEqual(dd.main(['walkthroughs/adoptdontshop-demo.json', '--api', 'https://api.example.com']), 2)


if __name__ == '__main__':
    unittest.main()
