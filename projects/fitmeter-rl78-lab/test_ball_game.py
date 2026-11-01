# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from ball_game import Game,PATHS,FRAME_MS,REFERENCE
class BallGame(unittest.TestCase):
 def move(self,g,target):
  while g.position!=target:
   name='left' if g.position>target else 'right';g.key(name);g.key(name,False)
 def test_moves_one_ball_per_beat_on_fixed_reference_paths(self):
  g=Game('A')
  for _ in range(24):g.step_frame()
  self.assertEqual([(b.path,b.phase)for b in g.balls],[(0,1),(1,8)])
  for _ in range(25):g.step_frame()
  self.assertEqual([(b.path,b.phase)for b in g.balls],[(0,1),(1,7)])
  self.assertEqual(len([e for e in g.events if e['event']=='ball_move']),2)
  self.assertEqual(min(y for p in PATHS for x,y in p),19)
 def test_catches_and_tempo_resets_at_score_milestones(self):
  for mode,target in [('A',100),('B',1000)]:
   g=Game(mode)
   for _ in range(100000):
    b=g.balls[g.turn];next_phase=b.phase+b.direction
    if b.pending or next_phase in (0,len(PATHS[b.path])-1):
     endpoint=b.phase if b.pending else next_phase;self.move(g,b.path if endpoint==0 else 2-b.path)
    g.step_frame()
    if g.score>=target:break
   self.assertFalse(g.over);self.assertEqual(g.score,target)
  a=Game('A');a.score=90;self.assertEqual(a.interval_frames,9);a.score=100;self.assertEqual(a.interval_frames,15)
  b=Game('B');b.score=900;self.assertEqual(b.interval_frames,10);b.score=1000;self.assertEqual(b.interval_frames,14)
 def test_late_catch_window_accepts_input_until_next_ball_update(self):
  g=Game('A');b=g.balls[0];b.phase=10;g.turn=0;g.countdown=1
  g.step_frame();self.assertTrue(b.pending);self.assertFalse(g.over)
  g.key('right');self.assertFalse(b.pending);self.assertEqual(g.score,1);self.assertEqual(b.direction,-1)
 def test_uncaught_ball_ends_game_and_new_game_can_select_all_counts(self):
  g=Game('A');b=g.balls[0];b.phase=10;g.turn=0;g.countdown=1;g.step_frame()
  for _ in range(60):g.step_frame()
  self.assertTrue(g.over);self.assertEqual(g.misses,1)
  for count in (1,2,3):g.new_game(count);self.assertEqual(len(g.balls),count);self.assertFalse(g.over)
 def test_sleep_freezes_everything_and_blanks_even_clock_and_ghosts(self):
  g=Game();g.advance(100);before=(g.frames,g.countdown,[(b.phase,b.direction)for b in g.balls])
  g.key('center');g.key('center',False);g.advance(10000)
  self.assertFalse(any(g.pixels(clock='12:34:56')));self.assertEqual(before,(g.frames,g.countdown,[(b.phase,b.direction)for b in g.balls]))
  g.key('center');g.key('center',False);self.assertTrue(any(g.pixels()))
 def test_ghosts_are_gray_current_sprites_black_clock_changes_in_corner(self):
  g=Game();self.assertIn(1,g.pixels());self.assertNotIn(1,g.pixels(False));self.assertIn(3,g.pixels())
  a=g.pixels(clock='12:34:56');b=g.pixels(clock='12:34:57');changed=[i for i in range(len(a))if a[i]!=b[i]]
  self.assertTrue(changed);self.assertTrue(all(i%96>=63 and i//96<5 for i in changed))
 def test_each_ball_has_its_measured_beep_pitch(self):
  g=Game('B')
  for _ in range(40):g.step_frame()
  moves=[e for e in g.events if e['event']=='ball_move'];self.assertEqual([e['path']for e in moves],[2,0,1])
  self.assertAlmostEqual(moves[0]['frequency_hz'],2048);self.assertAlmostEqual(moves[1]['frequency_hz'],1260.3076923)
  self.assertAlmostEqual(moves[2]['frequency_hz'],1638.4)
 def test_elapsed_partitioning_is_deterministic_and_repeat_edges_ignored(self):
  a=Game();b=Game();a.advance(400)
  for _ in range(100):b.advance(4)
  self.assertEqual(a.pixels(),b.pixels());self.assertEqual(a.events,b.events)
  a.key('right');a.key('right');self.assertEqual(a.position,2)
if __name__=='__main__':unittest.main()
