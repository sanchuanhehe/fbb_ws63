/* Exercise the real timing/channel guards with the complete observer ABI.
 * Existing native/clock stubs are models, not radio or hardware evidence. */
#define main service_without_observer_main
#include "test_service_timing.c"
#undef main
int main(void)
{ return service_without_observer_main(); }
