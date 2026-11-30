namespace Lib
{
    public class Order { public static Order Make() => null; }
    public interface IHandler<T> { }
    public interface IPlain { }
    public class Box<T> { public class Inner { } }
    public record Rec<T>(T V);
}
namespace System.Collections.Mine { public class Bag { } }
namespace Shop
{
    public class Lib
    {
        public class Order { }
        public class Box<T> { public class Inner { } }
    }
}
