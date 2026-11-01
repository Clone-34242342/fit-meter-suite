# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from ball_game import Game
class BallGame(unittest.TestCase):
 def move(self,g,target):
  while g.position!=target:
   name='left' if g.position>target else 'right';g.key(name);g.key(name,False)
 def test_catches_speed_up_and_movement_is_immediate(self):
  g=Game(seed=123)
  for _ in range(400):
   arriving=[b for b in g.balls if b.phase==11]
   if arriving:self.move(g,arriving[0].target)
   g.advance(g.interval_ms)
  self.assertEqual(g.misses,0);self.assertEqual(g.score,100);self.assertEqual(g.interval_ms,140)
 def test_sleep_freezes_game_and_blanks_lcd(self):
  g=Game();g.advance(100);before=[(b.phase,b.target) for b in g.balls]
  g.key('center');g.key('center',False);g.advance(10000)
  self.assertFalse(any(g.pixels()));self.assertEqual(before,[(b.phase,b.target) for b in g.balls])
  g.key('center');g.key('center',False);self.assertTrue(any(g.pixels()));self.assertEqual(g.accumulator,100)
 def test_three_misses_end_game_and_restart_resets_it(self):
  g=Game()
  for _ in range(100):
   arrivals=[b for b in g.balls if b.phase==11]
   if arrivals:self.move(g,(arrivals[0].target+1)%3)
   g.advance(240)
   if g.over:break
  self.assertTrue(g.over);self.assertEqual(g.misses,3);score=g.score;g.advance(10000);self.assertEqual(g.score,score)
  g.new_game('A');self.assertEqual(len(g.balls),2);self.assertFalse(g.over);self.assertEqual(g.score,0)
 def test_repeated_down_events_do_not_repeat_moves(self):
  g=Game();g.key('right');g.key('right');self.assertEqual(g.position,2)
  g.key('right',False);g.key('left');self.assertEqual(g.position,1)
 def test_elapsed_partitioning_and_seed_are_deterministic(self):
  a=Game(seed=42);b=Game(seed=42)
  for _ in range(2):a.advance(240)
  for _ in range(120):b.advance(4)
  self.assertEqual(a.pixels(),b.pixels());self.assertEqual(a.events,b.events)
if __name__=='__main__':unittest.main()
