from download import DownloadControl

control = DownloadControl()

assert not control.is_cancelled()
assert not control.should_delete_downloaded()

control.request_cancel(delete_downloaded=False)

assert control.is_cancelled()
assert not control.should_delete_downloaded()

control = DownloadControl()

control.request_cancel(delete_downloaded=True)

assert control.is_cancelled()
assert control.should_delete_downloaded()

print("Visi testai sekmingi!")