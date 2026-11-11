from download import DownloadControl

control = DownloadControl()

# 1. Pradinė būsena
assert not control.is_cancelled()
assert not control.should_delete_downloaded()

# 2. Sustabdymas paliekant failus
control.request_cancel(delete_downloaded=False)

assert control.is_cancelled()
assert not control.should_delete_downloaded()

# 3. Naujas atsisiuntimas
control = DownloadControl()

# 4. Sustabdymas ištrinant failus
control.request_cancel(delete_downloaded=True)

assert control.is_cancelled()
assert control.should_delete_downloaded()

print("Visi testai sekmingi!")