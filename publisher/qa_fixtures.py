"""Synthetic data for offline checks. Never load live publishing history."""
EP = [dict(episode=n, filename=f"{n:03}.mp4", source=f"{n:03}.mp4",
           title=f"Episode {n}", caption=f"Caption {n}", size=3)
      for n in range(1, 101)]
